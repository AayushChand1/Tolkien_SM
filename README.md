# Tolkien_SM

A MapLibre GL style that draws the real world as a pen-and-ink parchment map.

| Path | What it is |
|---|---|
| `ancient_map_updated.json` | The style. Load this in the web tool or Maputnik. |
| `sprite/` | Icons, patterns and textures (four files per version; the style names the one it uses). **Generated, do not edit.** |
| `glyphs/` | IM Fell English. The style uses `IMFellEnglish-Italic` only. |
| `tools/build_sprite.py` | Draws the sprite. |
| `tools/icons/` | Finished @2x drawings (buildings, volcano, first mountain variants) the script packs in. |

## Changing a drawing

```bash
python3 tools/build_sprite.py
```

Needs Pillow and numpy; takes about 20 seconds and gives the same result every time.
Tree size and spacing are in `build()`, mountain arrangements in `CLUSTERS`, hills in `HILLS`,
the halo width in `MOUNTAIN_HALO`. The script puts a version in the sprite's file name and updates the `sprite` line in the style, so commit both. Older versions can be deleted once nobody has the old style cached (a day is plenty).

## Where things are decided in the style

| To change | Edit |
|---|---|
| Sea and coast below zoom 9 | `water_low`, `water_outline_low`, `water_outline_low_echo`, `water_outline_low_echo2` |
| Shaded relief below zoom 8 | `natural_earth` (`raster-opacity`, or `visibility: none` to remove it) |
| Forests between zoom 9 and 13.5 | `wood_grove_*`, `wood_copse_*`, `wood_pair_*`, `wood_tree_*` place whole trees, biggest group first, each only where it fits (`symbol-spacing` and `icon-padding` set how many; closer is slower; drawings are in `GROVES`), `landcover_wood_xs/_s` fill large interiors, `landcover_wood_edge_*` hides trees the pattern would cut, `landcover_wood_tint` is the olive wash |
| Hill or mountain | the `600` (metres) in `mountain_peak`, in `icon-image`, `icon-size` and `text-offset` |
| Which drawing a peak gets | elevation modulo 3 picks the plain, `_b` or `_c` variant |
| Which places count as historic | the `poi_historic` filter. Tiles only have the classes `castle` and `monument`, so palaces, forts, tombs and ruins tagged `attraction` or `museum` are recognised by words in their English name |
| Microstate labels | `label_country_minor`, kept below city labels so Vatican City does not hide Rome |
