# Using a downloaded car

Download a finished car model from the web, and Claude splits it into the parts the showroom needs: the doors open, the wheels turn, and the steering wheel, paint, glass and lights all end up where they belong. Then you look at a comparison picture, point out what was recognized wrong, run it once more, and the new car is ready.

There are two ways to do it: in Claude (recommended, nothing to install) or on your own computer.

## Pick a car first

Search a site such as Sketchfab for "Lamborghini Revuelto SV" and check three things: **the doors are separate pieces, there is an interior, and the doors are closed**.

| Download format | How well it works |
| --- | --- |
| **GLB, glTF** | Best: colors, textures and author information are all inside |
| .blend, FBX | Works, a few colors may have to be filled in |
| OBJ | Usable, but glow and transparency sometimes get lost, so there is more to correct |
| rar, 7z | Cannot be opened. Unpack it and pack it again as a zip |

A zip from the site does not have to be unpacked. If you can choose the texture size, take 2K: anything larger is wasted, and a file that is too big may fail to upload.

## Option 1: in Claude

1. **Upload the file.** Add the downloaded file to the chat and say "replace the car with this one". Also paste the address of the download page, the author's name and the license (the line that says License).
2. **Wait a minute or two.** Claude runs the import tool. The downloaded file is only read as data; programs hidden inside it are never run.
3. **Look at the comparison picture.** The original is on the left, the split car in the middle, and the car with its doors open on the right. You also get a report that says which parts were not recognized.
4. **Correct it.** Plain words are enough, for example "the red strip at the back is the taillight" or "front and rear are swapped". Claude notes it down and runs the tool again; one or two rounds are usually enough. The most common questions are:
   - Which color is the paint? (If this is wrong, changing the body color does nothing.)
   - Which strips are the lights? (Many models paint the lights on a texture, where the computer cannot recognize them.)
   - Where are the edges of the doors? (If the doors are not separate, they have to be cut along the shut lines of the real car.)
5. **Replace the car.** Try the new car first: open a door, get in, start the engine. If everything works, make the replacement final.

## Option 2: on your own computer

1. Install Python 3.13 and tick "Add Python to PATH" in the installer.
2. Open a command line in the project folder (Windows: type `cmd` into the address bar of the folder and press Enter) and run the line below. It downloads a few hundred MB and is needed only once:
   ```
   python -m pip install bpy==5.3.1 numpy scipy pillow
   ```
3. Create an empty folder `downloads` in the project folder, put the model into it and run this (replace `car.zip` with the name of your file):
   ```
   python blender/import_car.py auto downloads/car.zip --out new_car
   ```
   Some technical output scrolls by; you can ignore it. When you see `Done in ... s`, it is finished.
4. Open the folder `new_car` and look at `comparison.png` and `report.txt`.
5. If something was recognized wrong, open `new_car/overrides.json` in Notepad and follow the instructions in it, for example `"m5": "taillight",`. The IDs are on the pictures in `new_car/details`. Then run the tool again with one more option at the end:
   ```
   python blender/import_car.py auto downloads/car.zip --out new_car --fix new_car/overrides.json
   ```
6. Try it out: double-click `start.bat`. When the browser has opened, add `new_car/web/` to the end of the address and press Enter.
7. When you are happy with it, make the replacement: first make a backup copy of the `assets` folder, then copy all files from `new_car/assets` into `assets` and choose "Replace". To go back, copy the files from the backup.

## When the result is not perfect

| The model | After the import |
| --- | --- |
| The doors are not separate | They are cut along the shut lines of the real car and given thickness; there may be small flaws near the cut |
| It has no interior | Only the exterior and the wheels are replaced, the interior stays ours |
| Screens and buttons are not separate | The screens are replaced with ours, the buttons are placed roughly where they belong |
| The whole car uses a single texture | Paint and lights have to be picked out of the texture, so their edges may not be clean |
| The doors are open | They cannot be closed. Get a version with closed doors |
| It is a compressed GLB (it says Draco) | It cannot be opened. Download another format |

## What to know about licenses

The model belongs to its author. Use it only as the license on the download page allows:

- **CC BY**: you may use it if you name the author. **CC BY-SA**: the modified model must carry the same license, too.
- **With NC**: not for making money. **With ND**: modified versions may not be published. Splitting the car into parts counts as modifying it, so it is for your own use only.
- **Standard, Editorial, paid models**: a public web page hands the model file to everyone. That is usually not allowed, so ask the author first.

The author's name, the address and the license are written to `assets/credits.json` and shown on the page under "Credits".
