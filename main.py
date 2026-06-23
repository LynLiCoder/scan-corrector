import tkinter as tk
from gui.main_window import MainWindow
from core import __version__


def main():
    root = tk.Tk()
    root.title(f"扫描件智能纠偏工具 v{__version__}")
    app = MainWindow(root)
    root.mainloop()

if __name__ == "__main__":
    main()