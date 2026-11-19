-- M9 part 4: message modes for chat about a selection on an optical map.
--
-- The optical chat now answers questions about a spot or an outlined area from what the run's
-- stored rasters say there, and it checks any language-model fallback text against the run's
-- record before showing it. Each reply is persisted with the path that produced it:
--
--   optical_selection_point        a question about the spot the user marked
--   optical_selection_area         a question about the area the user outlined
--   optical_selection_unavailable  the selection could not be read (outside the run, a raster
--                                  missing or unreadable); the reply says so in plain words
--   optical_grounded_rejected      a model answer that failed the checks, replaced by a fixed reply
--   optical_learn                  a knowledge question answered from the curated reference notes
--                                  (what WorldCover, Sentinel-2 and the indices are), with their sources
--   optical_record_cite            how to credit and cite a map from the run: the credit lines and
--                                  references, with the sources they rest on numbered
--
-- Without these the first such reply would fail its insert and abort the NDJSON stream
-- mid-response.
--
-- A strict superset of 20261016002000_m9_optical_chat_message_modes.sql, which it supersedes:
-- the deploy lists only this file, because replaying the narrower set once a row holds one of
-- the new modes fails with "violated by some row". Re-runnable, and every existing row still
-- satisfies it.

alter table public.messages
  drop constraint if exists messages_mode_check;

alter table public.messages
  add constraint messages_mode_check
  check (
    mode is null
    or mode = any (
      array[
        'macro_cached',
        'macro_live',
        'micro',
        'hybrid',
        'grounded',
        'insufficient_evidence',
        'grounded_rag',
        'grounded_rag_failed',
        'scene_record_detector_count',
        'scene_record_detector_presence',
        'scene_record_detector_location',
        'scene_record_environment',
        'scene_record_scene_description',
        'scene_record_visual_evidence',
        'optical_record_download',
        'optical_record_spectral',
        'optical_record_similarity',
        'optical_record_change',
        'optical_record_trust',
        'optical_record_imagery',
        'optical_record_method',
        'optical_record_area',
        'optical_record_summary',
        'optical_record_cite',
        'optical_refusal',
        'optical_insufficient',
        'optical_grounded',
        'optical_grounded_failed',
        'optical_grounded_rejected',
        'optical_learn',
        'optical_selection_point',
        'optical_selection_area',
        'optical_selection_unavailable'
      ]
    )
  );
