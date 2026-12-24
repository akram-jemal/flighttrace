# FlightTrace

FlightTrace is part of our research project on drone forensics at Zayed University. It compares DJI Fly flight logs with the files found on a drone's memory card, so you can see whether the two agree. We built and tested it with a DJI Mavic Air 2.

## Run it

You need Python 3.12 or newer. Download the repository and open a terminal in its folder.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flighttrace --open
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flighttrace --open
```

This analyzes our [sample flights](samples/README.md) and opens the viewer. Pick a flight, jump to an event, or select a card file to see the matching moment. The ← and → keys move one frame at a time.

## Results

Everything is saved in the `report` folder. Open `Open_FlightTrace.html` for the viewer. The `results` folder inside it holds the figures and these tables:

| File | Contents |
| --- | --- |
| `media_comparison.csv` | Each card file and the shutter press and photo flag that followed it |
| `shutter_presses.csv` | Each shutter press and the photo or video that explains it |
| `clock_offsets.csv` | Time difference between the card and the phone |
| `events.csv` | Start and end of every photo, video, tracking and flight event |
| `flights.csv` | Duration, height, speed and battery for each flight |
| `controls.csv` | How much the pilot used the sticks |
| `quality.csv` | File hashes, skipped frames, time gaps and GPS status |

A match in time is a lead, not proof. A missing photo flag does not mean that a file was changed.

## Use your own data

1. Put your decoded flight logs in a folder as `flight_1.csv`, `flight_2.csv` and so on. They need the same columns as the sample. JSON files from the decoder below also work.
2. To compare card files, add a `media.csv` to the same folder. Use flag 1 for a live file and 2 for a deleted one.

   ```csv
   id,name,flag,created_gst
   108,_JI_0069.JPG,2,2026-12-17 10:33:49
   ```

3. Run it with a new output folder for each case.

   ```bash
   python -m flighttrace --input ../my-logs --output ../my-report
   ```

Card times are read as Gulf time (UTC+4) unless they include an offset, such as `2026-12-17T10:33:49+01:00`. Log times are read as UTC unless they include one. Results are always in Gulf time.

A card file matches events up to 5 seconds after its creation time. Change this with `--window`, for example `--window 3`.

## Decode a DJI log

Skip this if your logs are already CSV or JSON. You need [Rust](https://rustup.rs) to decode the `.txt` records saved by DJI Fly. Newer logs are encrypted and also need a [DJI application key](https://github.com/dji-sdk/FlightRecordParsingLib) and an internet connection.

```bash
cargo build --locked --manifest-path decoder/Cargo.toml
read -rs DJI_API_KEY && export DJI_API_KEY  # paste your key, then press Enter
./decoder/target/debug/flighttrace-decode FlightRecord.txt ../my-logs/flight_1.json
```

The decoder uses [dji-log-parser](https://github.com/dronerefly/dji-log-parser).
