"""Affichage par DirectX 11 (DXGI) des images dessinées en OpenGL — la méthode de Wallpaper Engine.

Pourquoi : depuis Windows 11 24H2 (et franchement en 26H2), une fenêtre classique glissée dans le
bureau (Progman / WorkerW) n'est plus composée à l'écran : le fond de Windows est dessiné par-dessus.
Une fenêtre créée avec WS_EX_NOREDIRECTIONBITMAP qui présente ses images par une chaîne d'échange
DXGI « flip » a sa propre surface dans DWM : elle est affichée, quelle que soit la version de Windows
(10 et 11), comme le fait Wallpaper Engine.

Deux façons de passer l'image d'OpenGL à DirectX :
- « dxgi »  : partage direct de la texture (extension WGL_NV_DX_interop2 : pilotes NVIDIA, AMD, Intel) ;
- « copie » : lecture des pixels par OpenGL puis envoi à DirectX (plus lent, marche partout).

Tout passe par ctypes (aucune dépendance) : les objets COM sont appelés par leur table de fonctions.
"""
import ctypes
from ctypes import wintypes as W

HRESULT = ctypes.c_long


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, s):
        h = s.replace("-", "")
        return cls(int(h[0:8], 16), int(h[8:12], 16), int(h[12:16], 16),
                   (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:32])))


IID_IDXGIDevice = GUID.of("54ec77fa-1377-44e6-8c32-88fd5f44c84c")
IID_IDXGIFactory2 = GUID.of("50c83a1c-e072-4c48-87b0-3630fa36a6d0")
IID_ID3D11Texture2D = GUID.of("6f15aaf2-d208-4e89-9ab4-489535d34f9c")


class DXGI_SAMPLE_DESC(ctypes.Structure):
    _fields_ = [("Count", W.UINT), ("Quality", W.UINT)]


class DXGI_SWAP_CHAIN_DESC1(ctypes.Structure):
    _fields_ = [("Width", W.UINT), ("Height", W.UINT), ("Format", W.UINT), ("Stereo", W.BOOL),
                ("SampleDesc", DXGI_SAMPLE_DESC), ("BufferUsage", W.UINT), ("BufferCount", W.UINT),
                ("Scaling", W.UINT), ("SwapEffect", W.UINT), ("AlphaMode", W.UINT), ("Flags", W.UINT)]


class D3D11_TEXTURE2D_DESC(ctypes.Structure):
    _fields_ = [("Width", W.UINT), ("Height", W.UINT), ("MipLevels", W.UINT), ("ArraySize", W.UINT),
                ("Format", W.UINT), ("SampleDesc", DXGI_SAMPLE_DESC), ("Usage", W.UINT), ("BindFlags", W.UINT),
                ("CPUAccessFlags", W.UINT), ("MiscFlags", W.UINT)]


DXGI_FORMAT_R8G8B8A8_UNORM = 28
DXGI_USAGE_RENDER_TARGET_OUTPUT = 0x20
DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL, DXGI_SWAP_EFFECT_FLIP_DISCARD = 3, 4
DXGI_SCALING_STRETCH, DXGI_ALPHA_MODE_IGNORE = 0, 3
D3D11_BIND_SHADER_RESOURCE, D3D11_BIND_RENDER_TARGET = 0x8, 0x20
D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20
DXGI_ERROR_DEVICE_REMOVED, DXGI_ERROR_DEVICE_RESET = 0x887A0005 - (1 << 32), 0x887A0007 - (1 << 32)

GL_TEXTURE_2D, GL_RGBA, GL_UNSIGNED_BYTE = 0x0DE1, 0x1908, 0x1401
GL_READ_FRAMEBUFFER, GL_DRAW_FRAMEBUFFER, GL_FRAMEBUFFER = 0x8CA8, 0x8CA9, 0x8D40
GL_COLOR_BUFFER_BIT, GL_NEAREST, GL_PACK_ALIGNMENT = 0x4000, 0x2600, 0x0D05
WGL_ACCESS_WRITE_DISCARD_NV = 0x0002


class DXError(OSError):
    pass


def _call(obj, index, restype, argtypes, *args):
    """Méthode n° `index` de l'objet COM `obj` (pointeur brut)."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])(obj, *args)


def _check(hr, what):
    if hr < 0:
        raise DXError(f"{what} : erreur 0x{hr & 0xFFFFFFFF:08X}")
    return hr


def _release(obj):
    if obj:
        _call(obj, 2, W.ULONG, [])


# ------------------------------------------------------------------ OpenGL (fonctions au-delà de 1.1)
_ogl = ctypes.WinDLL("opengl32")
_wglGetProcAddress = _ogl.wglGetProcAddress
_wglGetProcAddress.restype, _wglGetProcAddress.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
glGenTextures = _ogl.glGenTextures
glGenTextures.restype, glGenTextures.argtypes = None, [ctypes.c_int, ctypes.POINTER(W.UINT)]
glDeleteTextures = _ogl.glDeleteTextures
glDeleteTextures.restype, glDeleteTextures.argtypes = None, [ctypes.c_int, ctypes.POINTER(W.UINT)]
glReadPixels = _ogl.glReadPixels
glReadPixels.restype = None
glReadPixels.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT, W.UINT, ctypes.c_void_p]
glPixelStorei = _ogl.glPixelStorei
glPixelStorei.restype, glPixelStorei.argtypes = None, [W.UINT, ctypes.c_int]


def gl_proc(name, restype, *argtypes):
    """Fonction OpenGL / WGL d'extension (un contexte doit être courant). None si absente."""
    p = _wglGetProcAddress(name.encode())
    if not p or p in (1, 2, 3, -1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
        return None
    return ctypes.WINFUNCTYPE(restype, *argtypes)(p)


def wgl_extensions(hdc):
    f = gl_proc("wglGetExtensionsStringARB", ctypes.c_char_p, W.HDC)
    if f:
        return (f(hdc) or b"").decode(errors="replace").split()
    f = gl_proc("wglGetExtensionsStringEXT", ctypes.c_char_p)
    return (f() or b"").decode(errors="replace").split() if f else []


class GLFuncs:
    """Fonctions OpenGL d'extension, propres au contexte courant."""
    def __init__(self, hdc, interop):
        self.BindFramebuffer = gl_proc("glBindFramebuffer", None, W.UINT, W.UINT)
        self.BlitFramebuffer = gl_proc("glBlitFramebuffer", None, *([ctypes.c_int] * 8), W.UINT, W.UINT)
        if not (self.BindFramebuffer and self.BlitFramebuffer):
            raise DXError("OpenGL sans glBlitFramebuffer")
        self.interop = False
        if interop:
            if "WGL_NV_DX_interop2" not in wgl_extensions(hdc) and "WGL_NV_DX_interop" not in wgl_extensions(hdc):
                raise DXError("le pilote OpenGL n'a pas WGL_NV_DX_interop2")
            H = ctypes.c_void_p
            self.DXOpenDevice = gl_proc("wglDXOpenDeviceNV", H, ctypes.c_void_p)
            self.DXCloseDevice = gl_proc("wglDXCloseDeviceNV", W.BOOL, H)
            self.DXRegisterObject = gl_proc("wglDXRegisterObjectNV", H, H, ctypes.c_void_p, W.UINT, W.UINT, W.UINT)
            self.DXUnregisterObject = gl_proc("wglDXUnregisterObjectNV", W.BOOL, H, H)
            self.DXLockObjects = gl_proc("wglDXLockObjectsNV", W.BOOL, H, ctypes.c_int, ctypes.POINTER(H))
            self.DXUnlockObjects = gl_proc("wglDXUnlockObjectsNV", W.BOOL, H, ctypes.c_int, ctypes.POINTER(H))
            if not all((self.DXOpenDevice, self.DXCloseDevice, self.DXRegisterObject, self.DXUnregisterObject,
                        self.DXLockObjects, self.DXUnlockObjects)):
                raise DXError("fonctions WGL_NV_DX_interop incomplètes")
            self.interop = True


# ------------------------------------------------------------------ appareil Direct3D 11 (un pour tous les écrans)
class Device:
    def __init__(self):
        d3d11 = ctypes.WinDLL("d3d11")
        create = d3d11.D3D11CreateDevice
        create.restype = HRESULT
        create.argtypes = [ctypes.c_void_p, W.UINT, ctypes.c_void_p, W.UINT, ctypes.c_void_p, W.UINT, W.UINT,
                           ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(W.UINT), ctypes.POINTER(ctypes.c_void_p)]
        self.dev, self.ctx = ctypes.c_void_p(), ctypes.c_void_p()
        level = W.UINT()
        hr = create(None, 1, None, D3D11_CREATE_DEVICE_BGRA_SUPPORT, None, 0, 7,     # matériel, D3D11_SDK_VERSION
                    ctypes.byref(self.dev), ctypes.byref(level), ctypes.byref(self.ctx))
        if hr < 0:      # vieux pilote : sans BGRA
            hr = create(None, 1, None, 0, None, 0, 7, ctypes.byref(self.dev), ctypes.byref(level), ctypes.byref(self.ctx))
        _check(hr, "D3D11CreateDevice")
        self.level = level.value
        # fabrique DXGI de l'adaptateur de l'appareil (celle qu'il faut pour CreateSwapChainForHwnd)
        dxgi_dev, adapter, self.factory = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        _check(_call(self.dev, 0, HRESULT, [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
                     ctypes.byref(IID_IDXGIDevice), ctypes.byref(dxgi_dev)), "IDXGIDevice")
        try:
            _check(_call(dxgi_dev, 7, HRESULT, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(adapter)), "GetAdapter")
            _check(_call(adapter, 6, HRESULT, [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
                         ctypes.byref(IID_IDXGIFactory2), ctypes.byref(self.factory)), "IDXGIFactory2 (Windows 8 ou plus)")
        finally:
            _release(adapter); _release(dxgi_dev)

    def texture(self, w, h):
        desc = D3D11_TEXTURE2D_DESC(w, h, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, DXGI_SAMPLE_DESC(1, 0), 0,
                                    D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE, 0, 0)
        tex = ctypes.c_void_p()
        _check(_call(self.dev, 5, HRESULT, [ctypes.POINTER(D3D11_TEXTURE2D_DESC), ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_void_p)],
                     ctypes.byref(desc), None, ctypes.byref(tex)), "CreateTexture2D")
        return tex

    def swapchain(self, hwnd, w, h):
        sc = ctypes.c_void_p()
        hr = -1
        for effect in (DXGI_SWAP_EFFECT_FLIP_DISCARD, DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL):   # Windows 10+ / 8
            desc = DXGI_SWAP_CHAIN_DESC1(w, h, DXGI_FORMAT_R8G8B8A8_UNORM, False, DXGI_SAMPLE_DESC(1, 0),
                                         DXGI_USAGE_RENDER_TARGET_OUTPUT, 2, DXGI_SCALING_STRETCH, effect,
                                         DXGI_ALPHA_MODE_IGNORE, 0)
            hr = _call(self.factory, 15, HRESULT,
                       [ctypes.c_void_p, W.HWND, ctypes.POINTER(DXGI_SWAP_CHAIN_DESC1), ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_void_p)],
                       self.dev, hwnd, ctypes.byref(desc), None, None, ctypes.byref(sc))
            if hr >= 0:
                break
        _check(hr, "CreateSwapChainForHwnd")
        _call(self.factory, 8, HRESULT, [W.HWND, W.UINT], hwnd, 0x2 | 0x1)   # pas d'Alt+Entrée / plein écran DXGI
        return sc

    def copy(self, dst, src):
        _call(self.ctx, 47, None, [ctypes.c_void_p, ctypes.c_void_p], dst, src)          # CopyResource

    def upload(self, dst, data, pitch):
        _call(self.ctx, 48, None, [ctypes.c_void_p, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT, W.UINT],
              dst, 0, None, data, pitch, 0)                                              # UpdateSubresource

    def close(self):
        _release(self.factory); _release(self.ctx); _release(self.dev)
        self.factory = self.ctx = self.dev = None


_DEVICE = None


def device():
    global _DEVICE
    if _DEVICE is None:
        _DEVICE = Device()
    return _DEVICE


# ------------------------------------------------------------------ un écran
class Presenter:
    """Chaîne d'échange DXGI d'une fenêtre ; reçoit l'image d'un framebuffer moderngl.

    hwnd : fenêtre d'affichage (créée avec WS_EX_NOREDIRECTIONBITMAP).
    ctx  : contexte moderngl courant ; hdc : son DC (pour les extensions WGL).
    """
    def __init__(self, hwnd, ctx, hdc, w, h, interop=True):
        self.w, self.h, self.ctx = w, h, ctx
        self.dev = device()
        self.gl = GLFuncs(hdc, interop)
        self.mode = "dxgi" if self.gl.interop else "copie"
        self.sc = self.dev.swapchain(hwnd, w, h)
        self.back = ctypes.c_void_p()
        _check(_call(self.sc, 9, HRESULT, [W.UINT, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
                     0, ctypes.byref(IID_ID3D11Texture2D), ctypes.byref(self.back)), "GetBuffer")
        self.tex = self.dev.texture(w, h)            # image intermédiaire (OpenGL écrit ici)
        self.gl_dev = self.gl_obj = None
        self.gl_name = W.UINT(0)
        if self.gl.interop:
            self.gl_dev = self.gl.DXOpenDevice(self.dev.dev)
            if not self.gl_dev:
                raise DXError("wglDXOpenDeviceNV refusé")
            glGenTextures(1, ctypes.byref(self.gl_name))
            self.gl_obj = self.gl.DXRegisterObject(self.gl_dev, self.tex, self.gl_name.value, GL_TEXTURE_2D,
                                                   WGL_ACCESS_WRITE_DISCARD_NV)
            if not self.gl_obj:
                raise DXError("wglDXRegisterObjectNV refusé")
            self._objs = (ctypes.c_void_p * 1)(self.gl_obj)
            self.target_tex = ctx.external_texture(self.gl_name.value, (w, h), 4, 0, "f1")
            # la texture partagée n'est utilisable par OpenGL que verrouillée (sinon framebuffer « incomplet »)
            if not self.gl.DXLockObjects(self.gl_dev, 1, self._objs):
                raise DXError("wglDXLockObjectsNV refusé")
            try:
                self.target = ctx.framebuffer(color_attachments=[self.target_tex])
            finally:
                self.gl.DXUnlockObjects(self.gl_dev, 1, self._objs)
        else:
            self.target_tex = ctx.texture((w, h), 4)
            self.target = ctx.framebuffer(color_attachments=[self.target_tex])
            self.pixels = ctypes.create_string_buffer(w * h * 4)

    def _blit_flipped(self, src_glo):
        """Copie l'image en la retournant : OpenGL compte les lignes depuis le bas, Direct3D depuis le haut."""
        g = self.gl
        g.BindFramebuffer(GL_READ_FRAMEBUFFER, src_glo)
        g.BindFramebuffer(GL_DRAW_FRAMEBUFFER, self.target.glo)
        g.BlitFramebuffer(0, 0, self.w, self.h, 0, self.h, self.w, 0, GL_COLOR_BUFFER_BIT, GL_NEAREST)
        g.BindFramebuffer(GL_FRAMEBUFFER, 0)

    def present(self, src_fb):
        """src_fb : framebuffer moderngl où l'image vient d'être dessinée."""
        if self.gl.interop and not self.gl.DXLockObjects(self.gl_dev, 1, self._objs):
            raise DXError("wglDXLockObjectsNV refusé")
        self._blit_flipped(src_fb.glo)
        if self.gl.interop:
            self.gl.DXUnlockObjects(self.gl_dev, 1, self._objs)   # OpenGL a fini : Direct3D peut lire
        else:
            glPixelStorei(GL_PACK_ALIGNMENT, 1)
            self.gl.BindFramebuffer(GL_READ_FRAMEBUFFER, self.target.glo)
            glReadPixels(0, 0, self.w, self.h, GL_RGBA, GL_UNSIGNED_BYTE, self.pixels)
            self.gl.BindFramebuffer(GL_FRAMEBUFFER, 0)
            self.dev.upload(self.tex, self.pixels, self.w * 4)
        self.dev.copy(self.back, self.tex)
        hr = _call(self.sc, 8, HRESULT, [W.UINT, W.UINT], 0, 0)    # Present, sans attendre l'écran
        if hr in (DXGI_ERROR_DEVICE_REMOVED, DXGI_ERROR_DEVICE_RESET):
            raise DXError("carte graphique réinitialisée (pilote mis à jour ?)")

    def close(self):
        try:
            if self.gl_obj:
                self.gl.DXUnregisterObject(self.gl_dev, self.gl_obj)
            if self.gl_dev:
                self.gl.DXCloseDevice(self.gl_dev)
            if self.gl_name.value:
                glDeleteTextures(1, ctypes.byref(self.gl_name))
        except Exception:
            pass
        _release(self.tex); _release(self.back); _release(self.sc)
        self.tex = self.back = self.sc = self.gl_obj = self.gl_dev = None
