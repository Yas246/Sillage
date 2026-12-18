"""Volume et sourdine du périphérique de rendu par défaut : l'API audio de
Windows (IMMDevice + IAudioEndpointVolume), sans dépendance. Sert à mettre le
son en sourdine VRAIMENT (le niveau est conservé), à le rétablir, et à lire
l'état pour le vérifier. Mesuré le 19/12 : l'ancien « mute » envoyait 20 fois
« volume bas » et perdait le niveau de l'utilisateur."""
import ctypes
from ctypes import POINTER, c_float, c_int, c_uint, c_void_p

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
RENDER, CONSOLE = 0, 0  # eRender, eConsole : la sortie par défaut


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")


class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")


IMMDevice._methods_ = [
    COMMETHOD([], HRESULT, "Activate",
              (["in"], POINTER(GUID), "iid"), (["in"], c_uint, "dwClsCtx"), (["in"], c_void_p, "pActivationParams"),
              (["out"], POINTER(POINTER(IAudioEndpointVolume)), "ppInterface")),
    COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], c_uint, "stgmAccess"), (["out"], POINTER(c_void_p), "ppProperties")),
    COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(c_void_p), "ppstrId")),
    COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_uint), "pdwState")),
]
IMMDeviceEnumerator._methods_ = [
    COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "dataFlow"), (["in"], c_uint, "dwStateMask"),
              (["out"], POINTER(c_void_p), "ppDevices")),
    COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "dataFlow"), (["in"], c_int, "role"),
              (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint")),
    COMMETHOD([], HRESULT, "GetDevice", (["in"], c_void_p, "pwstrId"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
]
IAudioEndpointVolume._methods_ = [
    COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
    COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
    COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint), "pnChannelCount")),
    COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float, "fLevelDB"), (["in"], c_void_p, "pguidEventContext")),
    COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "fLevel"), (["in"], c_void_p, "pguidEventContext")),
    COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float), "pfLevelDB")),
    COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
    COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint, "nChannel"), (["in"], c_float, "fLevelDB"),
              (["in"], c_void_p, "pguidEventContext")),
    COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint, "nChannel"), (["in"], c_float, "fLevel"),
              (["in"], c_void_p, "pguidEventContext")),
    COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pfLevelDB")),
    COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pfLevel")),
    COMMETHOD([], HRESULT, "SetMute", (["in"], c_int, "bMute"), (["in"], c_void_p, "pguidEventContext")),
    COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(ctypes.c_int), "pbMute")),
]


def _endpoint():
    """Le volume maître de la sortie par défaut. Lève RuntimeError s'il n'y a
    aucune sortie audio (ou si l'API est indisponible)."""
    try:
        try:
            comtypes.CoInitialize()
        except OSError:
            pass  # COM est déjà initialisé sur ce thread dans un autre mode (pywin32, la luminosité) : on l'utilise tel quel
        énum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, clsctx=comtypes.CLSCTX_ALL, interface=IMMDeviceEnumerator)
        périph = énum.GetDefaultAudioEndpoint(RENDER, CONSOLE)
        if not périph:
            raise RuntimeError("aucune sortie audio par défaut")
        return périph.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"API audio indisponible : {e}") from e


def état_du_son() -> tuple:
    """(sourdine active ?, volume de 0.0 à 1.0) de la sortie par défaut."""
    vol = _endpoint()
    return bool(vol.GetMute()), float(vol.GetMasterVolumeLevelScalar())


def mettre_en_sourdine(muet: bool) -> tuple:
    """Met (muet = True) ou retire (False) la sourdine, sans toucher au niveau.
    Retour (état était déjà celui demandé ?, état de la sourdine lu ensuite, volume)."""
    vol = _endpoint()
    avant = bool(vol.GetMute())
    if avant != muet:
        vol.SetMute(1 if muet else 0, None)
    return avant == muet, bool(vol.GetMute()), float(vol.GetMasterVolumeLevelScalar())
