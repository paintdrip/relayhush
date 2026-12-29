#[allow(dead_code)]
#[path = "call_cues.rs"]
mod call_cues;
use call_cues::Cue;
use std::{env, fs, io::Write, path::PathBuf};
fn main() {
    let root = PathBuf::from(env::args_os().nth(1).expect("fixture reference output"));
    assert_eq!(root.file_name().unwrap(), "known-cues");
    fs::create_dir(&root).expect("fresh private fixture directory");
    for (name, cue) in [
        ("mute", Cue::Mute),
        ("unmute", Cue::Unmute),
        ("deafen", Cue::Deafen),
        ("undeafen", Cue::Undeafen),
    ] {
        let w = cue.wave();
        assert!((480..=12000).contains(&w.len()) && w[0..4] == *b"RIFF" && w[36..40] == *b"data");
        let p = root.join(format!("{name}.pcm"));
        fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(p)
            .unwrap()
            .write_all(&w[44..])
            .unwrap();
    }
}
