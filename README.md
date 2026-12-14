# Pokémon Proxy

Render EX-era Pokémon decklists with Python using PhotoCraft, a bespoke .psd template (my own tweaks on top of [Metagross101](https://www.deviantart.com/metagross101)'s), and scan artwork.

Most scans of this era look ugly especially when printed, this script lets you make ready to print proxies with a good looking template and 1:1 fonts, increasing playability by a good margin.

Here's some comparisons:

<img src="examples/comparisons/dark-electrode.png" width="640" alt="Dark Electrode, Team Rocket Returns 4. Original scan on the left, rendered proxy on the right.">

[Arcanine ex](examples/comparisons/arcanine-ex.png) · [Rocket’s Poké Ball](examples/comparisons/rockets-poke-ball.png) · [Grass Energy](examples/comparisons/grass-energy.png)

<details>
<summary>Close-ups</summary>

Scan vs proxy.

![Dark Electrode name, HP and Lightning symbol](examples/comparisons/dark-electrode-header.png)
![Arcanine ex lettering and foil border](examples/comparisons/arcanine-ex-header.png)

Earlier design studies · [Type orb](examples/comparisons/dark-electrode-orb.jpg) · [Panel rim](examples/comparisons/dark-electrode-rim.jpg) · [Dual-type fade](examples/comparisons/dark-electrode-fade.jpg) · [Team Rocket R](examples/comparisons/rocket-r.png)

</details>

## Setup

You need Python 3.9+ and [PhotoCraft](https://github.com/storytold/photocraft/releases) (tested with 0.23.1), which is a Photoshop alternative that ships with a great CLI that allows us to work programmatically on .PSD files.

On macOS, download and unzip the [PhotoCraft CLI for macOS](https://github.com/storytold/photocraft/releases/download/v0.23.1/photocraft-cli-0.23.1-macos-universal.zip). On Windows select the install folder or `photocraft.exe` and setup will find the adjacent `photocraft-cli.exe`. On Linux you're on your own, I guess there's a `photocraft-cli` for you too.

```sh
python -m pip install -r requirements.txt
python setup.py
```

Setup saves the PhotoCraft path in `.pokemonproxy.json` and lets you download missing [fonts](fonts/README.md) from [Pokémon Aaah!](https://pokemonaaah.net/art/fonts/)

Everything you need is in there.

If it complains about some "can't find python" use `python3` in the terminal instead.

## Render

Save a Limitless or PTCG Live export as a text file. Try the [sample deck](examples/decklists/Templates.txt) or a single card.

```sh
python scripts/deck.py examples/decklists/Templates.txt
python scripts/proxy.py "Arcanine ex"
```

The deck command downloads scans. Once you have all the PNGs, you can use them in Proxxied (it will create the bleed automatically, just keep that setting on Auto), or create a PDF with the right proporting however you like.

For custom art, save a replacement in `images/upscaled/` with the same filename and framing as the crop in `images/raw/`.
