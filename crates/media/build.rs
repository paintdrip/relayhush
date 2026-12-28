fn main() {
    println!("cargo:rustc-check-cfg=cfg(relayhush_pinned_track_gain)");
    println!("cargo:rerun-if-changed=.relayhush-participant-gain");
    if std::fs::read_to_string(".relayhush-participant-gain")
        .is_ok_and(|marker| marker == "reviewed-pinned-remote-gain-v1\n")
    {
        println!("cargo:rustc-cfg=relayhush_pinned_track_gain");
    }
}
