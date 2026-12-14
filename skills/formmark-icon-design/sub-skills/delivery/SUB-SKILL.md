---
name: delivery
description: Shipping an icon set from FormMark as an icon font with CSS and a cheatsheet, as SVG, PNG, PDF and code files, or as app icons, with the person asked before files are written. Use when asked to build, export or hand off icons.
---

# Delivery

## Icon font

`cmd_build_iconfont` writes the font (TTF, WOFF2), a CSS file with one class per icon, a JSON map of names to code points and an HTML cheatsheet. Code points are stable: an icon keeps its code point across builds, so pages that use the font do not break. Ligatures (`cmd_icon_set_ligature`) let the icon's name typed as text show the icon.

## Files and code

`cmd_export_icons` writes per-icon files in the formats chosen: SVG (with `currentColor`), PNG at sizes, PDF, Android vector drawables, an Xcode asset catalogue, React, Vue and Svelte components, and an SVG sprite. `cmd_export_presets` lists saved choices; use one when the person has a preset for their project.

## Consent

Builds and exports write files, so the person is asked first with every argument shown, even from a dock tab. Before the call, say in one sentence what will be written and where. If they decline, do not retry another way; ask what they want instead.

## After

Report the paths the result names: the font, the CSS and the cheatsheet for an icon font, or the folder and the file count for an export. `cmd_build_verify` checks a built font round trips through its tables.
