"""Barra de título y borde de la ventana pintados con los colores del tema (Windows 10/11). En otros sistemas no hace nada."""
import sys


def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)            # COLORREF de Windows: 0x00BBGGRR


def paint(root, dark, caption, text, border):
    """Barra oscura o clara según el tema y, en Windows 11, color de barra, de texto y de borde. Devuelve True si pudo aplicar algo."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def put(attr, value):
            v = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
        ok = put(20, 1 if dark else 0) == 0 or put(19, 1 if dark else 0) == 0      # barra clara u oscura (el número cambió entre versiones de Windows 10)
        put(35, _rgb(caption))                                                     # color de la barra (Windows 11)
        put(36, _rgb(text))                                                        # color del texto de la barra (Windows 11)
        put(34, _rgb(border))                                                      # color del borde fino (Windows 11)
        return ok
    except Exception:
        return False
