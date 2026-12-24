# FlightTrace

**Compare DJI Fly camera and controller activity with files found on a memory card.**

A deleted photograph can leave a directory entry on the card and a shutter press on the phone. Do the two agree? FlightTrace puts both records on the same clock, shows the measured differences and lets you inspect the frames behind each result.

We built this tool for a controlled indoor DJI Mavic Air 2 investigation. It produces an offline viewer, publication figures and CSV tables. The sample runs locally without a drone, Rust, a DJI account or an API key.

## Run the sample

Download and extract the repository. Open a terminal in the directory containing this README. Use Python 3.12 or newer. On macOS or Linux run the following.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flighttrace
python -m unittest discover -s tests
```

On Windows PowerShell use these commands.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flighttrace
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The program prints a short summary and any data quality warnings. Add `--open` to open the viewer when it finishes, or double-click **report/Open_FlightTrace.html**. Keep its results folder beside it. Select a flight, jump to a camera event and use the frame buttons or the ← and → keys to check the surrounding samples. The table of card files links each match to its frame. The viewer needs no server.

## Try one investigation

1. Open `report/results/media_comparison.csv` and find `_JI_0069.JPG`. The card recorded 10:33:49 GST. The shutter press followed by 2.369 seconds and the photo flag by 3.184 seconds.
2. Select Flight 1 and jump to the shutter press at 10:33:51.369. Step forward to see the photo flag. Compare the two timestamps with the card time.
3. Repeat for photo 0077 in Flight 2. A shutter press appears at 10:37:50.743. There is no photo flag in the five-second window. A missing flag alone cannot prove an edit or deletion.

The [sample notes](samples/README.md) describe the three real flights and our selection of card entries. The 10,538 frames cover three video intervals totaling 79.323 seconds. All 13 in-log stills had a nearby shutter press. Nine had a nearby photo flag. The tests check these observations against the included data.

## Terms

| Term | Meaning |
| --- | --- |
| Card | The memory card from the drone |
| Card time | The creation time in the card's directory, stored as `created_gst` |
| Live or deleted | Whether the directory entry is allocated (flag 1) or unallocated (flag 2). A deleted entry does not prove that the content can be recovered |
| Shutter press | The controller's shutter button became active (`rc.shutterButton`) |
| Photo flag | The camera reported taking a photo (`camera.isPhoto`) |
| Still | One photo, whatever its file extension |
| Frame | One row of flight data, not a video frame |

Output columns are lowercase, always present and in a fixed order. A blank cell means that nothing applied. Columns ending in `_gst` are clock times in UTC+4, and columns ending in `_s` are seconds.

## Read the results

| File under report/results | What to examine |
| --- | --- |
| Figures.pdf and PNG files | A common timeline, motion and controller plots for each flight, and photo offsets |
| flights.csv | Airborne time, tracking duration, recording overlap, height, speed and battery |
| events.csv | Start and end times, zero-based frame indices and camera angle at onset |
| controls.csv | Time above 5%, 10% and 20% stick deflection by activity |
| media_comparison.csv | Signed offsets to nearest events and qualifying forward matches |
| shutter_presses.csv | Each shutter press, with the still or recording change that explains it |
| clock_offsets.csv | Spread of the still offsets and the constant clock lag they allow |
| quality.csv | Input SHA-256, skipped frames, repeated timestamps, largest gap, GPS and card status |

We count each continuous run of a true flag once. A sample represents the interval to the next timestamp. Repeated timestamps preserve order and add zero time. A state active on the last row ends at that row for measurement. The actual stop may be later. Check large gaps before interpreting durations.

The matching window includes 0 through 5 seconds after the card time. The nearest event can be earlier or much later. Check the signed offset and the forward count separately. A blank forward offset means no qualifying event. A row outside all logs or inside overlapping logs stays unmatched. `shutter_shared_with` and `photo_shared_with` name other files matched to the same event. The window was chosen for this experiment. Check clock drift and local time before applying it elsewhere.

`shutter_presses.csv` works in the other direction. A press marked `nothing` has no matching still in the inventory and no recording change in the two seconds after it. It may point to a missing file, or the camera may have ignored the press. In the sample all 18 presses are explained.

`clock_offsets.csv` assumes card times are cut to whole seconds. A constant clock lag then spreads the offsets over less than one second. The sample shutter offsets spread over 0.898 seconds, which allows a card clock 2.10 to 2.20 seconds behind the phone. This does not rule out drift or sampling delay.

The indoor records have no usable GPS fix. Integrated speed estimates horizontal travel, while yaw describes orientation. Neither supplies a geographical route. ActiveTrack cannot identify a person. File recovery, header inspection and password validation require separate evidence.

## Analyze your own files

Keep private data outside the repository. Put one or more files in a separate input folder. Name them `flight_1.csv`, `flight_2.csv` and so on, starting at 1 without gaps. You can also use nested JSON arrays from the decoder with the same numbering. Use one format per flight. Match the [required columns](flighttrace/inputs.py) and the units in the sample. Use ISO 8601 timestamps with UTC offsets. Naive telemetry timestamps are interpreted as UTC. Frames with a blank field are skipped and counted in `quality.csv`, never filled in. A file is rejected if more than 5% of its frames are incomplete. Frame numbers always refer to the source file, counting from zero.

```bash
python -m flighttrace --input ../my-logs --output ../my-report
```

Use a fresh output directory per case. A rerun replaces matching outputs and warns about older files left behind. If your folder has no `media.csv`, the flight plots still work. FlightTrace never substitutes the sample inventory.

For card comparisons, include a UTF-8 file named `media.csv` alongside the flights.

```csv
id,name,flag,created_gst
108,_JI_0069.JPG,2,2026-12-17 10:33:49
```

Use a numeric object ID, a simple filename, flag 1 for a live file or 2 for a deleted entry (allocated and unallocated in Autopsy), and the card creation time. Naive card times use Gulf Standard Time (Asia/Dubai, UTC+4). Supply explicit offsets for other zones. Include selected JPEGs and MP4s. The sample includes a .pdf entry independently identified as JPEG. Only include such entries after checking their content. The analyzer trusts the inventory and does not inspect media bytes. Extra columns such as `modified_gst` and `mime` in the sample are ignored.

## Optional Rust decoder

If you already have CSVs or decoded JSON, skip this step. The [Rust wrapper](decoder/src/main.rs) uses [dji-log-parser](https://github.com/dronerefly/dji-log-parser) 0.9.0 for DJI Fly TXT records. Aircraft DAT exports from DJI Assistant 2 use a different format. The paper calls its decoder `telemetry_decoder`. The program here is named `flighttrace-decode`.

Install Rust and Cargo. Build the decoder before setting a key. For encrypted logs (version 13 and later), use your own [DJI flight record parsing application key](https://github.com/dji-sdk/FlightRecordParsingLib). The parser sends a keychain request to DJI. Only process records you have permission to submit for decoding. The following example uses macOS zsh and a private directory outside the repository.

```zsh
cargo build --locked --manifest-path decoder/Cargo.toml
mkdir -p ../my-logs
(
  read -s "DJI_API_KEY?DJI application key: "
  echo
  export DJI_API_KEY
  ./decoder/target/debug/flighttrace-decode ../private/FlightRecord.txt ../my-logs/flight_1.json
)
python -m flighttrace --input ../my-logs --output ../my-report
```

The prompt hides input and the variable leaves scope when the subshell exits. For older unencrypted logs, run the executable directly without a key. The decoder refuses to overwrite an existing JSON file. JSON can contain identifiers and precise locations. Keep it private.

## Build on the code

- **Study another event.** Add the field to the appropriate list in `inputs.py`, supply it in your data, and add a named mask to the event loop in `analysis.py`. Use the edge tests as a starting point for held buttons and interrupted signals.
- **Test another time window.** Run with `--window 3` and a separate `--output` directory, then compare the counts with the five-second baseline. Column names and plot labels follow the window.
- **Design a figure.** Use the elapsed time array in `figures.py` or read `events.csv` directly. The viewer template uses plain HTML, CSS and JavaScript.
- **Repeat the experiment.** Record ground truth independently, keep unmodified controls and compare results by flight. Report how many events were missing or ambiguous.

## Sharing safely

The public sample keeps flight times and case filenames. Review institutional permissions before release. The ignore file helps exclude common private outputs. Always inspect staged files with `git diff --cached --stat` and `git diff --cached`. Never commit secrets, raw case files or unreviewed reports. The HTML embeds telemetry. If you expose a key, revoke or rotate it.

When citing this work, identify FlightTrace, the repository URL, the exact commit and the dataset used. Cite the upstream parser separately if you use the decoder. The code is released under the [MIT License](LICENSE). The sample data describes a real experiment, so read the [sample notes](samples/README.md) before redistributing it.
