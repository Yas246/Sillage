//! Volume et vraie sourdine du périphérique de rendu par défaut via COM natif
//! (`IMMDeviceEnumerator` + `IMMDevice` + `IAudioEndpointVolume`).
//! Port exact de `src/winaudio.py` (conserve le niveau de volume).

use windows::Win32::Media::Audio::{
    eConsole, eRender, Endpoints::IAudioEndpointVolume, IMMDeviceEnumerator, MMDeviceEnumerator,
};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_ALL, COINIT_MULTITHREADED,
};

struct GardeCom(bool);

impl GardeCom {
    fn init() -> Self {
        let hr = unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) };
        Self(hr.is_ok())
    }
}

impl Drop for GardeCom {
    fn drop(&mut self) {
        if self.0 {
            unsafe { CoUninitialize() };
        }
    }
}

fn endpoint_volume() -> Result<IAudioEndpointVolume, String> {
    let _com = GardeCom::init();
    unsafe {
        let enumerator: IMMDeviceEnumerator =
            CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)
                .map_err(|e| format!("CoCreateInstance MMDeviceEnumerator : {e}"))?;
        let device = enumerator
            .GetDefaultAudioEndpoint(eRender, eConsole)
            .map_err(|e| format!("aucune sortie audio par défaut : {e}"))?;
        let vol: IAudioEndpointVolume = device
            .Activate(CLSCTX_ALL, None)
            .map_err(|e| format!("Activate IAudioEndpointVolume : {e}"))?;
        Ok(vol)
    }
}

/// Retourne `(sourdine_active, volume_0_a_1)`.
pub fn etat_du_son() -> Result<(bool, f32), String> {
    let vol = endpoint_volume()?;
    unsafe {
        let mute = vol.GetMute().map_err(|e| format!("GetMute : {e}"))?.as_bool();
        let level = vol
            .GetMasterVolumeLevelScalar()
            .map_err(|e| format!("GetMasterVolumeLevelScalar : {e}"))?;
        Ok((mute, level))
    }
}

/// Met (`muet = true`) ou retire (`false`) la sourdine sans toucher au niveau.
/// Retour `(deja_dans_cet_etat, etat_lu_apres, volume)`.
pub fn mettre_en_sourdine(muet: bool) -> Result<(bool, bool, f32), String> {
    let vol = endpoint_volume()?;
    unsafe {
        let avant = vol.GetMute().map_err(|e| format!("GetMute : {e}"))?.as_bool();
        if avant != muet {
            vol.SetMute(muet, std::ptr::null())
                .map_err(|e| format!("SetMute : {e}"))?;
        }
        let apres = vol.GetMute().map_err(|e| format!("GetMute après : {e}"))?.as_bool();
        let niveau = vol
            .GetMasterVolumeLevelScalar()
            .map_err(|e| format!("GetMasterVolumeLevelScalar : {e}"))?;
        Ok((avant == muet, apres, niveau))
    }
}
