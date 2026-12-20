//! Lecture et réglage de la luminosité de l'écran intégré via WMI (`ROOT\WMI`)
//! et COM `IWbemServices::ExecMethod("WmiSetBrightness")` (validé en Spike S3).

use serde::Deserialize;
use windows::core::{BSTR, Interface};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED,
};
use windows::Win32::System::Variant::{VARENUM, VARIANT};
use windows::Win32::System::Wmi::{
    IWbemClassObject, IWbemLocator, IWbemServices, WbemLocator, WBEM_GENERIC_FLAG_TYPE,
};
use wmi::{COMLibrary, WMIConnection};

#[derive(Deserialize, Debug)]
struct BrightnessRow {
    #[serde(rename = "CurrentBrightness")]
    current_brightness: u8,
}

/// Luminosité de l'écran intégré en %, ou None si aucun écran ne la publie.
/// Exécuté sur un thread MTA dédié pour éviter `RPC_E_CHANGED_MODE` après un appel UIA (STA).
pub fn luminosite_ecran() -> Option<u8> {
    std::thread::scope(|s| {
        s.spawn(|| {
            let com = COMLibrary::new().ok()?;
            let wmi_con = WMIConnection::with_namespace_path("ROOT\\WMI", com).ok()?;
            let rows: Vec<BrightnessRow> = wmi_con
                .raw_query("SELECT CurrentBrightness FROM WmiMonitorBrightness")
                .ok()?;
            rows.first().map(|r| r.current_brightness)
        })
        .join()
        .ok()
        .flatten()
    })
}

fn wmi_set_via_com_interne(val: u8) -> Result<(), String> {
    unsafe {
        let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
        let need_uninit = hr.is_ok();
        let res = (|| -> Result<(), String> {
            let loc: IWbemLocator = CoCreateInstance(&WbemLocator, None, CLSCTX_INPROC_SERVER)
                .map_err(|e| format!("CoCreateInstance : {e}"))?;
            let svc: IWbemServices = loc
                .ConnectServer(
                    &BSTR::from("ROOT\\WMI"),
                    &BSTR::new(),
                    &BSTR::new(),
                    &BSTR::new(),
                    0,
                    &BSTR::new(),
                    None,
                )
                .map_err(|e| format!("ConnectServer : {e}"))?;
            securiser_proxy(svc.as_raw());
            let objs = svc
                .ExecQuery(
                    &BSTR::from("WQL"),
                    &BSTR::from("SELECT * FROM WmiMonitorBrightnessMethods"),
                    WBEM_GENERIC_FLAG_TYPE(0),
                    None,
                )
                .map_err(|e| format!("ExecQuery : {e}"))?;
            securiser_proxy(objs.as_raw());

            let mut class_def = None;
            svc.GetObject(
                &BSTR::from("WmiMonitorBrightnessMethods"),
                Default::default(),
                None,
                Some(&mut class_def),
                None,
            )
            .map_err(|e| format!("GetObject : {e}"))?;
            let class_def: IWbemClassObject =
                class_def.ok_or("Classe WmiMonitorBrightnessMethods introuvable")?;
            let mut in_sig = None;
            class_def
                .GetMethod(
                    &BSTR::from("WmiSetBrightness"),
                    0,
                    &mut in_sig,
                    std::ptr::null_mut(),
                )
                .map_err(|e| format!("GetMethod : {e}"))?;
            let in_sig: IWbemClassObject = in_sig.ok_or("Pas de signature WmiSetBrightness")?;

            let mut traites = 0usize;
            loop {
                let mut fetched = 0u32;
                let mut obj_buf = [None];
                let hr = objs.Next(5000, &mut obj_buf, &mut fetched);
                if hr.is_err() {
                    return Err(format!("Next : {}", hr.ok().unwrap_err()));
                }
                if fetched == 0 {
                    break; // WBEM_S_NO_MORE_DATA : l'énumération est terminée
                }
                let Some(obj) = obj_buf[0].take() else {
                    break;
                };
                securiser_proxy(obj.as_raw());
                traites += 1;
                let in_inst = in_sig.SpawnInstance(0).map_err(|e| format!("SpawnInstance : {e}"))?;

                let mut vt_timeout = VARIANT::default();
                (*vt_timeout.Anonymous.Anonymous).vt = VARENUM(19); // VT_UI4
                (*vt_timeout.Anonymous.Anonymous).Anonymous.ulVal = 1;
                if in_inst.Put(&BSTR::from("Timeout"), 0, &vt_timeout, 0).is_err() {
                    (*vt_timeout.Anonymous.Anonymous).vt = VARENUM(3); // VT_I4
                    (*vt_timeout.Anonymous.Anonymous).Anonymous.lVal = 1;
                    in_inst
                        .Put(&BSTR::from("Timeout"), 0, &vt_timeout, 0)
                        .map_err(|e| format!("Put Timeout : {e}"))?;
                }

                let mut vt_brightness = VARIANT::default();
                (*vt_brightness.Anonymous.Anonymous).vt = VARENUM(17); // VT_UI1
                (*vt_brightness.Anonymous.Anonymous).Anonymous.bVal = val;
                if in_inst
                    .Put(&BSTR::from("Brightness"), 0, &vt_brightness, 0)
                    .is_err()
                {
                    (*vt_brightness.Anonymous.Anonymous).vt = VARENUM(3); // VT_I4
                    (*vt_brightness.Anonymous.Anonymous).Anonymous.lVal = val as i32;
                    in_inst
                        .Put(&BSTR::from("Brightness"), 0, &vt_brightness, 0)
                        .map_err(|e| format!("Put Brightness : {e}"))?;
                }

                let mut path_var = VARIANT::default();
                obj.Get(&BSTR::from("__RELPATH"), 0, &mut path_var, None, None)
                    .map_err(|e| format!("Get __RELPATH : {e}"))?;
                let path_str = (*(*path_var.Anonymous.Anonymous).Anonymous.bstrVal).clone();
                svc.ExecMethod(
                    &path_str,
                    &BSTR::from("WmiSetBrightness"),
                    WBEM_GENERIC_FLAG_TYPE(0),
                    None,
                    &in_inst,
                    None,
                    None,
                )
                .map_err(|e| format!("ExecMethod : {e}"))?;
            }
            if traites == 0 {
                return Err("Aucune instance WmiMonitorBrightnessMethods".into());
            }
            Ok(())
        })();
        if need_uninit {
            CoUninitialize();
        }
        res
    }
}

// WMI exige le niveau d'emprunt « impersonation ». Mesuré le 20/12 : dès qu'une lecture
// UIA a eu lieu dans le processus, `ExecQuery` répond WBEM_E_ACCESS_DENIED (0x80041003)
// tant que la couverture de sécurité des proxys n'a pas été posée explicitement.
#[link(name = "ole32")]
unsafe extern "system" {
    fn CoSetProxyBlanket(
        proxy: *mut core::ffi::c_void,
        service_authentification: u32,
        service_autorisation: u32,
        nom_serveur: *const u16,
        niveau_authentification: u32,
        niveau_emprunt: u32,
        infos_auth: *const core::ffi::c_void,
        capacites: u32,
    ) -> windows::core::HRESULT;
}

fn securiser_proxy(proxy: *mut core::ffi::c_void) {
    const RPC_C_AUTHN_WINNT: u32 = 10;
    const RPC_C_AUTHN_LEVEL_CALL: u32 = 3;
    const RPC_C_IMP_LEVEL_IMPERSONATE: u32 = 3;
    let resultat = unsafe {
        CoSetProxyBlanket(
            proxy,
            RPC_C_AUTHN_WINNT,
            0,
            std::ptr::null(),
            RPC_C_AUTHN_LEVEL_CALL,
            RPC_C_IMP_LEVEL_IMPERSONATE,
            std::ptr::null(),
            0,
        )
    };
    if resultat.is_err() {
        // Certains proxys WMI refusent une couverture explicite (E_NOINTERFACE) : l'essai
        // lui-même suffit, l'écriture est tentée dans tous les cas.
        log::info!("CoSetProxyBlanket : {}", resultat.ok().unwrap_err());
    }
}

fn wmi_set_via_com(val: u8) -> Result<(), String> {
    std::thread::scope(|s| {
        s.spawn(move || wmi_set_via_com_interne(val))
            .join()
            .map_err(|_| "panic thread WMI".to_string())?
    })
}

/// Fixe la luminosité puis relit (avec second essai si la luminosité adaptative a réécrit).
pub fn fixer_luminosite(pourcentage: u8) -> Option<u8> {
    let cible = pourcentage.min(100);
    let poser = || {
        if let Err(e) = wmi_set_via_com(cible) {
            log::warn!("luminosité : {e}");
            if std::env::var("SILLAGE_DEBUG").is_ok() {
                eprintln!("[luminosite] {e}");
            }
        }
    };
    poser();
    std::thread::sleep(std::time::Duration::from_millis(250));
    let mut obtenue = luminosite_ecran();
    if obtenue
        .map(|o| (o as i32 - cible as i32).abs() > 2)
        .unwrap_or(true)
    {
        poser();
        std::thread::sleep(std::time::Duration::from_millis(500));
        obtenue = luminosite_ecran();
    }
    obtenue
}
