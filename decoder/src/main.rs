//! Optional DJI Fly TXT decoder. Never log key material or raw API errors.
use dji_log_parser::DJILog;
use std::{env, fs, io::Write, process::ExitCode};

fn decode() -> Result<(), &'static str> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    if args.len() != 2 {
        return Err("Usage: flighttrace-decode INPUT.txt NEW_OUTPUT.json");
    }
    let bytes = fs::read(&args[0]).map_err(|_| "Cannot read input")?;
    let log = DJILog::from_bytes(bytes).map_err(|_| "Invalid DJI Fly record")?;
    let keys = if log.version >= 13 {
        let key = env::var("DJI_API_KEY").map_err(|_| "Set DJI_API_KEY locally")?;
        if key.trim().is_empty() {
            return Err("Empty DJI_API_KEY");
        }
        Some(log.fetch_keychains(key.trim()).map_err(|_| "DJI key request failed")?)
    } else {
        None
    };
    let frames = log.frames(keys).map_err(|_| "Frame decoding failed")?;
    if frames.is_empty() {
        return Err("No telemetry frames");
    }
    let json = serde_json::to_vec(&frames).map_err(|_| "JSON serialization failed")?;
    let mut options = fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let mut file = options.open(&args[1]).map_err(|_| "Choose a new writable output path")?;
    file.write_all(&json).map_err(|_| "Incomplete output: check available space")?;
    println!("Decoded {} frames. Keep the JSON private.", frames.len());
    Ok(())
}

fn main() -> ExitCode {
    match decode() {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("{message}");
            ExitCode::FAILURE
        }
    }
}
