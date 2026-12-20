//! Spike S4 : WinRT Windows.Devices.Radios en LECTURE SEULE (jamais SetStateAsync).

use windows::Devices::Radios::Radio;

fn main() {
    let access = Radio::RequestAccessAsync().expect("RequestAccessAsync").get().expect("access get");
    println!("AccessStatus = {access:?}");
    let radios = Radio::GetRadiosAsync().expect("GetRadiosAsync").get().expect("radios get");
    for r in radios {
        let kind = r.Kind().unwrap();
        let name = r.Name().unwrap().to_string();
        let state = r.State().unwrap();
        println!("  radio : kind={kind:?} | nom={name:?} | etat={state:?}");
    }
}
