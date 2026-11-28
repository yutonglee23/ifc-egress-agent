# Task C8 (Codex): add the three missing evidence images

`outputs/verification/thresholds_check.md` (git-ignored, for the author only) embeds six images from `outputs/verification/img/`, but three are missing: `table_b1_office.png`, `table_b2.png`, `def_travel_distance.png`. Create them. Write only those three files; do not modify anything else.

Render these pages of `data/raw/fs_code/fs_code2011.pdf` (PDF page numbers as shown in a PDF viewer, 1-based) to PNG, about 1600 px wide, full page (do not crop):
- `table_b1_office.png` ← PDF page 34 (Table B1)
- `table_b2.png` ← PDF page 43 (Table B2)
- `def_travel_distance.png` ← PDF page 27 (Part A, definition of "Travel distance")

No PDF renderer is installed in the Python environment and nothing may be installed. On Windows you can use the built-in WinRT API `Windows.Data.Pdf` from PowerShell 5.1: `Add-Type -AssemblyName System.Runtime.WindowsRuntime`, load `Windows.Storage.StorageFile` and `Windows.Data.Pdf.PdfDocument` as WinRT types, open the file, `GetPage(index)` (0-based), `RenderToStreamAsync` into an `InMemoryRandomAccessStream` with `PdfPageRenderOptions.DestinationWidth = 1600`, and await the async operations through `System.WindowsRuntimeSystemExtensions.AsTask` obtained by reflection. Keep the script ASCII-only.

Check each PNG: it exists, its width is about 1600 px, and it is not blank (for example, the file is larger than 50 KB). In your final message, list the three files with their sizes and the command you used.
