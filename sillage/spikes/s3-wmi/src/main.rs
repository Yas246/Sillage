//! Spike S3 : lecture et écriture (à la valeur lue) de la luminosité WMI root\wmi.

use serde::Deserialize;
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED,
};
use windows::Win32::System::Variant::{VARENUM, VARIANT};
use windows::Win32::System::Wmi::{
    IWbemClassObject, IWbemLocator, IWbemServices, WbemLocator, WBEM_GENERIC_FLAG_TYPE,
};
use windows_core::BSTR;
use wmi::{COMLibrary, WMIConnection};

#[derive(Deserialize, Debug)]
struct BrightnessRow {
    #[serde(rename = "CurrentBrightness")]
    current_brightness: u8,
}

fn wmi_set_via_com(val: u8) -> Result<(), String> {
    unsafe {
        let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
        let need_uninit = hr.is_ok();
        let res = (|| -> Result<(), String> {
            let loc: IWbemLocator = CoCreateInstance(&WbemLocator, None, CLSCTX_INPROC_SERVER)
                .map_err(|e| format!("CoCreateInstance: {e}"))?;
            let svc: IWbemServices = loc
                .ConnectServer(&BSTR::from("ROOT\\WMI"), &BSTR::new(), &BSTR::new(), &BSTR::new(), 0, &BSTR::new(), None)
                .map_err(|e| format!("ConnectServer: {e}"))?;
            let objs = svc
                .ExecQuery(
                    &BSTR::from("WQL"),
                    &BSTR::from("SELECT * FROM WmiMonitorBrightnessMethods"),
                    WBEM_GENERIC_FLAG_TYPE(0),
                    None,
                )
                .map_err(|e| format!("ExecQuery: {e}"))?;
            let mut fetched = 0u32;
            let mut obj_buf = [None];
            objs.Next(5000, &mut obj_buf, &mut fetched)
                .ok()
                .map_err(|e| format!("Next: {e}"))?;
            let obj: IWbemClassObject = obj_buf[0].take().ok_or("Aucune instance WmiMonitorBrightnessMethods")?;
            let mut class_def = None;
            svc.GetObject(&BSTR::from("WmiMonitorBrightnessMethods"), Default::default(), None, Some(&mut class_def), None)
                .map_err(|e| format!("GetObject: {e}"))?;
            let class_def: IWbemClassObject = class_def.ok_or("Classe WmiMonitorBrightnessMethods introuvable")?;
            let mut in_sig = None;
            class_def.GetMethod(&BSTR::from("WmiSetBrightness"), 0, &mut in_sig, std::ptr::null_mut())
                .map_err(|e| format!("GetMethod: {e}"))?;
            let in_sig: IWbemClassObject = in_sig.ok_or("Pas de signature in")?;
            let in_inst = in_sig.SpawnInstance(0).map_err(|e| format!("SpawnInstance: {e}"))?;

            let mut cur_t = VARIANT::default();
            let mut cur_b = VARIANT::default();
            let mut pt = 0i32;
            let mut pb = 0i32;
            let _ = in_inst.Get(&BSTR::from("Timeout"), 0, &mut cur_t, Some(&mut pt), None);
            let _ = in_inst.Get(&BSTR::from("Brightness"), 0, &mut cur_b, Some(&mut pb), None);
            println!("  CIMTYPE : Timeout={pt} Brightness={pb}");

            // WMI IWbemClassObject::Put : Timeout (uint32) accepte VT_I4 (3) et Brightness (uint8) VT_UI1 (17)
            // (ou VT_UI4 = 19 selon la version WMI : on teste VT_UI4 puis VT_I4)
            let mut vt_timeout = VARIANT::default();
            (*vt_timeout.Anonymous.Anonymous).vt = VARENUM(19); // VT_UI4
            (*vt_timeout.Anonymous.Anonymous).Anonymous.ulVal = 1;
            if in_inst.Put(&BSTR::from("Timeout"), 0, &vt_timeout, 0).is_err() {
                (*vt_timeout.Anonymous.Anonymous).vt = VARENUM(3); // VT_I4
                (*vt_timeout.Anonymous.Anonymous).Anonymous.lVal = 1;
                in_inst.Put(&BSTR::from("Timeout"), 0, &vt_timeout, 0)
                    .map_err(|e| format!("Put Timeout: {e}"))?;
            }

            let mut vt_brightness = VARIANT::default();
            (*vt_brightness.Anonymous.Anonymous).vt = VARENUM(17); // VT_UI1
            (*vt_brightness.Anonymous.Anonymous).Anonymous.bVal = val;
            if in_inst.Put(&BSTR::from("Brightness"), 0, &vt_brightness, 0).is_err() {
                (*vt_brightness.Anonymous.Anonymous).vt = VARENUM(3); // VT_I4
                (*vt_brightness.Anonymous.Anonymous).Anonymous.lVal = val as i32;
                in_inst.Put(&BSTR::from("Brightness"), 0, &vt_brightness, 0)
                    .map_err(|e| format!("Put Brightness: {e}"))?;
            }

            let mut path_var = VARIANT::default();
            obj.Get(&BSTR::from("__RELPATH"), 0, &mut path_var, None, None)
                .map_err(|e| format!("Get __RELPATH: {e}"))?;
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
            .map_err(|e| format!("ExecMethod: {e}"))?;
            Ok(())
        })();
        if need_uninit {
            CoUninitialize();
        }
        res
    }
}

fn lire_luminosite(wmi_con: &WMIConnection) -> u8 {
    let rows: Vec<BrightnessRow> = wmi_con
        .raw_query("SELECT CurrentBrightness FROM WmiMonitorBrightness")
        .expect("SELECT CurrentBrightness");
    rows[0].current_brightness
}

fn main() {
    let com = COMLibrary::new().expect("COMLibrary");
    let wmi_con = WMIConnection::with_namespace_path("ROOT\\WMI", com).expect("WMIConnection ROOT\\WMI");
    let avant = lire_luminosite(&wmi_con);
    println!("Luminosité lue (crate wmi) : {avant}%");

    match wmi_set_via_com(avant) {
        Ok(()) => {
            let apres = lire_luminosite(&wmi_con);
            println!("COM ExecMethod(WmiSetBrightness, 1, {avant}) : OK (relu={apres}%)");
        }
        Err(e) => {
            println!("COM ExecMethod échec : {e}");
        }
    }
}
