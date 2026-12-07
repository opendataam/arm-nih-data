"""Semantic checks of a stored collection.

The collector verifies the server responses while it runs. The checks here verify the stored result instead. They
read only the collection manifest, the discovery file and the command log of one source, so they can be repeated at
any time and they catch a collection that was assembled, merged or edited incorrectly.

Four questions are answered for every source:

worksheet_composition  Does every state hold exactly the worksheets of its dashboard?
selection_applied      Does every stored worksheet report the filter and parameter values of its state?
state_effect           Does every additional state differ from the default state of its dashboard?
value_coverage         Is every published filter combination, filter value and parameter value accounted for?

The module is pure: it performs no network or file access.
"""

from itertools import product

from .decode import filter_identity, is_complete, is_expandable, selects_all, shown_values

ERROR = "ERROR"
WARN = "WARN"
CHECKS = ("worksheet_composition", "selection_applied", "state_effect", "value_coverage")
ADDITIONAL = ("filter_value", "parameter_value")
EXPANDED = ("expanded", "expanded_from_all")


def expansion(definition: dict) -> str:
    if is_expandable(definition):
        return "expanded"
    if is_complete(definition):
        return "expanded_from_all"
    if definition["values"] and selects_all(definition):
        return "all_selected"
    return "not_expandable"


def selected_fields(record: dict) -> list[str]:
    return [item["global_field_name"] for item in record.get("selection") or []]


def is_list_parameter(parameter: dict) -> bool:
    return parameter["domain_type"] == "list" and bool(parameter["values"])


def collection_report(manifest: dict, discovery: dict, commands: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return the controls of every dashboard and the issues found in the stored collection of one source."""
    source_id = manifest["source_id"]
    issues = []

    def issue(check_name: str, severity: str, details: str, state_id: str | None = None, worksheet_name: str | None = None) -> None:
        issues.append({"source_id": source_id, "issue_seq": len(issues), "check_name": check_name, "severity": severity,
                       "state_id": state_id, "worksheet_name": worksheet_name, "details": details})

    states = {state["state_id"]: state for state in manifest["states"]}
    snapshots = {state_id: {} for state_id in states}
    for record in manifest["worksheets"]:
        if record["state_id"] not in states:
            issue("worksheet_composition", ERROR, "worksheet snapshot belongs to a state that the manifest does not list",
                  record["state_id"], record["worksheet_name"])
            continue
        snapshots[record["state_id"]][record["worksheet_name"]] = record
    dashboards = {dashboard["state_id"]: dashboard for dashboard in discovery["dashboards"]}
    declared = {sheet["sheet"]: sheet for sheet in discovery["sheets"]}
    children = {}
    for state in manifest["states"]:
        if state["state_id"] not in dashboards:
            children.setdefault(state.get("parent_state_id"), []).append(state)

    # worksheet_composition
    collected = {dashboard["dashboard_name"] for dashboard in dashboards.values()}
    for sheet in discovery["sheets"]:
        if sheet["isDashboard"] and sheet["isVisible"] and sheet["sheet"] not in collected:
            issue("worksheet_composition", ERROR, f"visible dashboard {sheet['sheet']!r} was not collected")
    for state_id, dashboard in dashboards.items():
        if state_id not in states:
            issue("worksheet_composition", ERROR, "default state of a collected dashboard is absent from the manifest", state_id)
            continue
        expected = set((declared.get(dashboard["dashboard_name"]) or {}).get("namesOfSubsheets") or [])
        for name in sorted(set(snapshots[state_id]) - expected):
            issue("worksheet_composition", ERROR, "worksheet is not part of the dashboard", state_id, name)
        for name in sorted(expected - set(snapshots[state_id])):
            issue("worksheet_composition", WARN, "worksheet of the dashboard was not rendered", state_id, name)
    for state_id, state in states.items():
        if state_id in dashboards:
            continue
        parent = state.get("parent_state_id")
        if parent not in dashboards or parent not in states:
            issue("worksheet_composition", ERROR, f"state has no collected dashboard as its parent: {parent!r}", state_id)
            continue
        for name, record in sorted(snapshots[state_id].items()):
            base = snapshots[parent].get(name)
            if base is None:
                issue("worksheet_composition", ERROR, "worksheet is absent from the default state of the dashboard", state_id, name)
            elif base["worksheet_index"] != record["worksheet_index"]:
                issue("worksheet_composition", ERROR, "worksheet index differs from the default state of the dashboard", state_id, name)

    # selection_applied and state_effect
    for state_id, state in states.items():
        method = state["extraction_method"]
        dashboard = dashboards.get(state.get("parent_state_id") if method in ADDITIONAL else state_id)
        if dashboard is None:
            continue
        selected = {item["global_field_name"]: item["value"] for item in state.get("selection") or []}
        parameters = {parameter["global_field_name"]: parameter["value"] for parameter in dashboard["parameters"]}
        if method == "parameter_value":
            parameters.update(selected)
        target = state.get("target_worksheet_name")
        if method == "filter_value":
            record = snapshots[state_id].get(target)
            if record is None:
                issue("selection_applied", ERROR, "filter state does not hold the worksheet that owns the filter", state_id, target)
            else:
                reported = {item["global_field_name"]: shown_values(item) for item in record["filters"]}
                for name, value in selected.items():
                    if reported.get(name) != [value]:
                        issue("selection_applied", ERROR, f"filter {name} reports {reported.get(name)!r}, the state selects {value!r}",
                              state_id, target)
        for name, record in sorted(snapshots[state_id].items()):
            context = {item["global_field_name"]: item["value"] for item in record["parameters"]}
            for parameter, value in context.items():
                if parameters.get(parameter) != value:
                    issue("selection_applied", ERROR, f"parameter {parameter} is recorded as {value!r}, the state has "
                          f"{parameters.get(parameter)!r}", state_id, name)
            if method == "parameter_value":
                for parameter in sorted(set(selected) - set(context)):
                    issue("selection_applied", ERROR, f"worksheet does not record the selected parameter {parameter}", state_id, name)
        if method in ADDITIONAL and state["parent_state_id"] in snapshots:
            base = snapshots[state["parent_state_id"]]
            for name, record in sorted(snapshots[state_id].items()):
                if name not in base or base[name]["sha256"] != record["sha256"]:
                    continue
                if name == target:
                    issue("state_effect", WARN, "the selection does not change the worksheet that owns the filter", state_id, name)
                else:
                    issue("state_effect", ERROR, "worksheet is stored although it is identical to the default state", state_id, name)

    # value_coverage and the controls of every dashboard
    controls = []
    for state_id, dashboard in dashboards.items():
        additional = children.get(state_id, [])
        definitions = dashboard["filters"]
        values_by_filter = {}
        for state in additional:
            target = state.get("target_worksheet_name")
            if state["extraction_method"] != "filter_value":
                continue
            for item in state["selection"]:
                definition = next((candidate for candidate in definitions.get(target, [])
                                   if candidate["global_field_name"] == item["global_field_name"]), None)
                if definition is not None:
                    values_by_filter.setdefault(filter_identity(target, definition), set()).add(item["value"])
        seen = set()
        for worksheet in dashboard["worksheets"]:
            filters = [item for item in definitions.get(worksheet, []) if is_expandable(item)]
            key = tuple(sorted(filter_identity(worksheet, item) for item in filters))
            if not filters or key in seen:
                continue
            seen.add(key)
            names = [item["global_field_name"] for item in filters]

            def combination(selection: list[dict], names=names) -> tuple:
                chosen = {item["global_field_name"]: item["value"] for item in selection}
                return tuple(chosen.get(name) for name in names)

            # A state of the same worksheet that selects one value of an all-selected filter is counted further below.
            expected = {values for values in product(*(item["values"] for item in filters))
                        if not all(item["selection"] == [value] for item, value in zip(filters, values, strict=True))}
            stored = {combination(state["selection"]) for state in additional
                      if state["extraction_method"] == "filter_value" and state.get("target_worksheet_name") == worksheet
                      and set(selected_fields(state)) == set(names)}
            skipped = {combination(item["selection"]) for item in discovery["skipped_combinations"]
                       if item["dashboard_name"] == dashboard["dashboard_name"] and item["worksheet_name"] == worksheet
                       and set(selected_fields(item)) == set(names)}
            missing = expected - stored - skipped
            if missing:
                issue("value_coverage", ERROR, f"{len(missing)} of {len(expected)} filter combinations have neither a state nor a "
                      f"recorded skip, for example {list(min(missing, key=repr))}", state_id, worksheet)
            if stored - expected:
                issue("value_coverage", ERROR, f"{len(stored - expected)} filter states select values outside the published "
                      f"domain, for example {list(min(stored - expected, key=repr))}", state_id, worksheet)
        seen = set()
        for worksheet in dashboard["worksheets"]:
            for item in definitions.get(worksheet, []):
                identity = filter_identity(worksheet, item)
                if not is_complete(item) or identity in seen:
                    continue
                seen.add(identity)
                name = item["global_field_name"]
                stored = {state["selection"][0]["value"] for state in additional
                          if state["extraction_method"] == "filter_value" and state.get("target_worksheet_name") == worksheet
                          and selected_fields(state) == [name]}
                skipped = {record["selection"][0]["value"] for record in discovery["skipped_combinations"]
                           if record["dashboard_name"] == dashboard["dashboard_name"] and record["worksheet_name"] == worksheet
                           and selected_fields(record) == [name]}
                missing = set(item["values"]) - stored - skipped
                if missing:
                    issue("value_coverage", ERROR, f"filter {name}: {len(missing)} of {len(item['values'])} values have neither a state "
                          f"nor a recorded skip, for example {min(missing, key=repr)!r}", state_id, worksheet)
                if stored - set(item["values"]):
                    issue("value_coverage", ERROR, f"filter {name}: {len(stored - set(item['values']))} filter states select values "
                          f"outside the published domain, for example {min(stored - set(item['values']), key=repr)!r}", state_id, worksheet)
        sequence = 0
        for worksheet in dashboard["worksheets"]:
            for item in definitions.get(worksheet, []):
                kind = expansion(item)
                covered = None
                if kind in EXPANDED:
                    covered = set(values_by_filter.get(filter_identity(worksheet, item), ()))
                    if len(item["selection"]) == 1:
                        covered.add(item["selection"][0])
                    covered &= set(item["values"])
                controls.append({
                    "source_id": source_id, "state_id": state_id, "control_seq": sequence, "control": "filter",
                    "worksheet_name": worksheet, "column_name": item["column"], "global_field_name": item["global_field_name"],
                    "domain_count": len(item["values"]), "selected_count": len(item["selection"]),
                    "default_value": item["selection"][0] if len(item["selection"]) == 1 else None,
                    "expansion": kind, "collected_value_count": None if covered is None else len(covered),
                    "affected_worksheet_count": len(set(item["target_sheets"]) | {worksheet}),
                })
                sequence += 1
        for parameter in dashboard["parameters"]:
            name = parameter["global_field_name"]
            listed = is_list_parameter(parameter)
            stored = {item["value"] for state in additional if state["extraction_method"] == "parameter_value"
                      for item in state["selection"] if item["global_field_name"] == name}
            if listed:
                requested = {entry["form"].get("valueString") for entry in commands
                             if entry["command"] == "set-parameter-value" and entry["purpose"] == "parameter"
                             and entry["dashboard_name"] == dashboard["dashboard_name"] and entry["form"].get("globalFieldName") == name}
                missing = set(parameter["values"]) - {parameter["value"]} - stored - requested
                if missing:
                    issue("value_coverage", ERROR, f"parameter {name}: {len(missing)} of {len(parameter['values'])} values have neither "
                          f"a state nor a recorded command, for example {min(missing, key=repr)!r}", state_id)
            controls.append({
                "source_id": source_id, "state_id": state_id, "control_seq": sequence, "control": "parameter",
                "worksheet_name": None, "column_name": parameter["column"], "global_field_name": name,
                "domain_count": len(parameter["values"]), "selected_count": 1, "default_value": parameter["value"],
                "expansion": "expanded" if listed else "not_expandable",
                "collected_value_count": len((stored & set(parameter["values"])) | {parameter["value"]}) if listed else None,
                "affected_worksheet_count": len((dashboard.get("parameter_worksheets") or {}).get(name, [])),
            })
            sequence += 1
    return controls, issues
