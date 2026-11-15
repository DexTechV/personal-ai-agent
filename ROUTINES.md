# ROUTINES.md — Detected patterns of Daniel's life
<!-- file: routines | boot: always | mutable: high (consolidator-owned) -->
<!-- Each block: confidence c, evidence count n, last seen. Promoted at n>=5. -->

## Place graph
- home <!-- c:1.0 s:manual -->
- university <!-- c:1.0 s:manual -->
- (gym, mosque, café, etc. — learned via geofence transitions)

## Routine blocks (learned — examples of the schema)
- block_id: rb_001
  pattern: "Sun/Tue 09:00-11:00 lecture window @university"
  <!-- c:0.4 n:2 s:calendar+geofence v:2026-11-14 | promote at n>=5 -->
- block_id: rb_002
  pattern: "focus collapse risk after 21:00"
  <!-- c:0.6 n:3 s:usage_stats v:2026-11-14 | verify verbally -->

## How I use this file
- Predict free windows between lectures → brief calls, work blocks.
- Choose wake time, commute buffer, study-block placement.
- Say WHY: "I suggested 11:30 because your evenings fill up and your
  focus drops after 9."
