# Indoor flight sample

We flew one DJI Mavic Air 2 indoors with an RC-N1 controller and DJI Fly on a Samsung Galaxy M22 on 17 December 2026. The files preserve the original sample order, event times and measurements. The three CSVs contain 6,692, 2,464 and 1,382 frames. We selected the 23 columns consumed by FlightTrace from the decoded 221-column exports. The tests check the column list and confirm that coordinates and satellite counts remain zero.

The 17 rows of media.csv are selected Autopsy directory records for 14 stills and three videos. They include a still before the first log, one JPEG with a PDF extension, and deleted entries. We retained a single live entry for photo 0072 and excluded backups, fragments, archives and duplicate recoveries. An unallocated entry alone cannot establish full file recovery.

The sample contains real times, filenames and case object numbers. It excludes original content, device serials, user accounts, app messages and key material. Treat these as records of one experiment. Get permission before redistributing the data or combining them with other identifying records.

## Reading media.csv

FlightTrace reads `id`, `name`, `flag` and `created_gst`. It ignores `modified_gst` and `mime`, which we kept for reference. Rows are sorted by Autopsy object ID, so photo 0072 comes last. Names are exactly as Autopsy listed them. Do not rename them.

| What you see | What it means |
| --- | --- |
| `_JI_` in place of `DJI_` | A deleted entry. FAT file systems overwrite the first character of a deleted name, and Autopsy shows `_` in its place. All three such rows have flag 2 |
| Modified one second before created | Every modified time falls on an even second, which fits the two-second resolution of FAT modified times. This is not a sign of tampering |
| Modified much later than created | Photos 0070, 0073 and 0076, which we changed after the flights |
| `application/octet-stream` | Autopsy did not recognize the content. Photo 0070 has a damaged header. Video 0065 is a deleted entry |

## Changes made after landing

We changed five photos on purpose. Every other still was left alone.

| Photo | Change | Entry in media.csv |
| --- | --- | --- |
| 0069 | Deleted | `_JI_0069.JPG`, deleted |
| 0070 | First four bytes overwritten with zeros | `DJI_0070.JPG`, live |
| 0073 | Extension changed to PDF, content still JPEG | `DJI_0073.pdf`, live |
| 0076 | Text appended after the image data | `DJI_0076.JPG`, live |
| 0077 | Placed in a password-protected RAR archive | `_JI_0077.JPG`, the deleted original |

Video 0065 also appears as a deleted entry. It is not one of the five photo changes.
