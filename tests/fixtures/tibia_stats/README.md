# Tibia stat recognition samples

Small crops from the user-authorized native Tibia interface captures on 2026-11-28.
`stats_<number>.png` are the visually checked training samples from the Skills panel.
They supply all ten digits. `soul_*_heldout.png` and `mana_*_heldout.png` are counter
samples from other locations and subsequent captures, including the number to the
right of the blue mana bar. Full screenshots remain in ignored `debug/` storage.

The stat font leaves single-pixel gaps between some digits (notably 87 and 54).
It must be segmented without the gap bridging needed by the food font.
The empty-ring crops check the same equipment slot across separate captures.
`empty_ring_native_capture.png` is the app's native capture of that unchanged
slot. It has small RGB differences from the saved reference and previously
scored 0.975558, below the 0.98 empty-slot cutoff.

`empty_ring_reselected_reference.png` and `empty_ring_reselected_capture.png`
show a later, tighter 29×29 selection. Comparing it to the previous 36×36
reference scored 0.796631. These verify that reselecting replaces and binds the
reference, rather than comparing a new crop against the old framing.
