"""The OS glue Nudge uses: winsys on Windows, linsys (KDE Plasma first) everywhere else.
Both modules offer the same functions; the rest of Nudge only imports from here."""
import socket
import sys
import threading
from typing import Callable

if sys.platform == "win32":
    from nudge.winsys import *  # noqa: F401,F403
else:
    from nudge.linsys import *  # noqa: F401,F403


def start_instance_server(on_open: Callable[[], None], port: int = 47821) -> bool:
    """False if Nudge already runs (then it's asked to open its window)."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows; elsewhere a taken port already fails bind
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(5)
    except OSError:
        srv.close()
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2) as c:
                c.sendall(b"open")
        except OSError:
            pass
        return False

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            conn.close()
            try:
                on_open()
            except Exception:
                pass

    threading.Thread(target=loop, daemon=True).start()
    return True
