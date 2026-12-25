//! Stable Windows managed desktop launcher; never launches server binaries.
mod runtime;

fn main() -> std::process::ExitCode {
    let args = std::env::args_os().skip(1).collect();
    match runtime::run(args) {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("Relayhush managed launcher: {error:?}");
            eprintln!("Usage: relayhush-manager.exe [--init <official-managed-desktop.zip>]");
            std::process::ExitCode::FAILURE
        }
    }
}
