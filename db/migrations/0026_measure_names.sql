-- 0026_measure_names.sql
--
-- Potential became Peak and Average became Consistency on 2026-09-29. The enum
-- values are a storage contract - the benchmark workbook's columns use the same
-- letters - so only the comment changes.

comment on type benchmark_measure is
    'P = Peak (the mean of an archer''s best rounds, how many depending on age '
    'category), A = Consistency (a trimmed mean of their rounds), F = Form (the '
    'best rounds of the last 12 months). A single competition score is converted '
    'on the A anchors, because those are the like-for-like comparison for one '
    'observation. The benchmark side still computes its own anchors as best-4, '
    'all and latest-4: the scale a world rank sets does not move because the '
    'archers'' side was redefined.';
