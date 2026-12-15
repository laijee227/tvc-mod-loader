"""Enable native-resolution Windows rendering before any Tk window exists."""
import os
def enable_dpi_awareness():
    if os.name!="nt":return
    import ctypes
    user=ctypes.windll.user32
    try:
        set_context=user.SetProcessDpiAwarenessContext
        set_context.argtypes=[ctypes.c_void_p];set_context.restype=ctypes.c_int
        # System-aware is deliberate: Tk 8.6's metrics are system-DPI based.
        # On the primary display Windows no longer bitmap-stretches the app.
        if set_context(ctypes.c_void_p(-2)):return
        # A manifest may already have established the process context.
        get_context=user.GetThreadDpiAwarenessContext
        get_context.restype=ctypes.c_void_p
        awareness=user.GetAwarenessFromDpiAwarenessContext
        awareness.argtypes=[ctypes.c_void_p];awareness.restype=ctypes.c_int
        if awareness(get_context())>=1:return
    except (AttributeError,OSError):pass
    try:ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError,OSError):user.SetProcessDPIAware()

def window_dpi(root):
    if os.name!="nt":return {"awareness":None,"dpi":None}
    import ctypes
    user=ctypes.windll.user32
    root.update_idletasks()
    hwnd=ctypes.c_void_p(root.winfo_id())
    user.GetWindowDpiAwarenessContext.argtypes=[ctypes.c_void_p]
    user.GetWindowDpiAwarenessContext.restype=ctypes.c_void_p
    user.GetAwarenessFromDpiAwarenessContext.argtypes=[ctypes.c_void_p]
    user.GetAwarenessFromDpiAwarenessContext.restype=ctypes.c_int
    user.GetDpiForWindow.argtypes=[ctypes.c_void_p]
    user.GetDpiForWindow.restype=ctypes.c_uint
    return {"awareness":user.GetAwarenessFromDpiAwarenessContext(user.GetWindowDpiAwarenessContext(hwnd)),
            "dpi":user.GetDpiForWindow(hwnd),"tk_scaling":float(root.tk.call("tk","scaling"))}
