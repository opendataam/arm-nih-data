import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

c = get_config()  # noqa: F821 - supplied by Jupyter
c.ServerApp.root_dir = str(ROOT)
c.LabApp.workspaces_dir = str(ROOT / ".jupyter" / "workspaces")
c.ServerApp.tornado_settings = {"ws_ping_timeout": 30000}
if sys.platform != "win32":
    c.KernelManager.transport = "ipc"
    c.KernelManager.ip = str(Path(tempfile.mkdtemp(prefix="jupyter-kernel-")) / "kernel")
