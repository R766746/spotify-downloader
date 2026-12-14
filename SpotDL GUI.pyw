"""Double-click this file to launch the SpotDL desktop playlist window."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    checkout = Path(__file__).resolve().parent
    python = checkout / ".venv" / "Scripts" / "pythonw.exe"
    if not python.is_file():
        from tkinter import messagebox

        messagebox.showerror(
            "SpotDL", "The spotDL virtual environment is missing from this checkout."
        )
        return

    if Path(sys.prefix).resolve() == (checkout / ".venv").resolve():
        os.chdir(checkout)
        from spotdl.gui import main as run_window

        run_window()
    else:
        subprocess.Popen([str(python), str(Path(__file__).resolve())], cwd=checkout)


if __name__ == "__main__":
    main()
