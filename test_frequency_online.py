"""Hardware-free checks of the frequency phase map and EEG epoch routing."""
import unittest

import numpy as np

from online_core import (Config, FrequencyPattern, EpochStream, LABEL, TRAIN_VALID,
                         STAGE, SEGMENT, VALID, INTENSITY, TRAIN, ONLINE, EdgeModelBank, metadata_columns)


class FrequencyOnlineTests(unittest.TestCase):
    def test_integer_frequency_cycles_and_keys(self):
        for m, expected in ((2, (10, 11)), (4, (9, 10, 11, 12))):
            for refresh in (120, 600):
                cfg = Config(task_m=m, refresh_rate=refresh).validate()
                pattern = FrequencyPattern(cfg)
                self.assertEqual(tuple(map(len, pattern.onsets)), expected)
                self.assertEqual(len(pattern.keys), 20 if m == 2 else (35 if refresh == 120 else 36))
                self.assertEqual(pattern.intensities(0), [1.] * m)
                for frame in range(refresh):
                    self.assertEqual(pattern.intensities(frame), pattern.intensities(frame + refresh))
                for frame in pattern.keys:
                    for edge in pattern.trigger_targets[frame]:
                        observed_frame = frame or refresh
                        self.assertEqual(pattern.key_for_transition(edge, observed_frame-1, observed_frame),
                                         (pattern.key_index[frame], observed_frame))

    def test_epoch_uses_displayed_phase_key_and_common_window(self):
        cfg = Config(task_m=2, refresh_rate=120, bands=((5., 95.),),
                     eeg_channels=(0, 1), reference_channels=(2,)).validate()
        pattern = FrequencyPattern(cfg)
        n = cfg.fs * 2
        raw = np.random.default_rng(4).normal(size=(n, 9))
        meta = np.zeros((n, len(metadata_columns(cfg.task_m))))
        meta[:, LABEL] = 1
        meta[:, TRAIN_VALID] = 1
        meta[:, STAGE] = TRAIN
        meta[:, SEGMENT] = 1
        meta[:, VALID] = 1
        frames = np.floor(np.arange(n) * cfg.refresh_rate / cfg.fs).astype(int)
        meta[:, INTENSITY:INTENSITY+cfg.task_m] = [pattern.intensities(int(f)) for f in frames]
        meta[:, INTENSITY+cfg.task_m] = 1  # stimulus_id
        meta[:, INTENSITY+cfg.task_m+1] = frames
        stream = EpochStream(cfg)
        epochs = []
        for start in range(0, n, 10):
            epochs.extend(stream.feed(raw[start:start+10], meta[start:start+10]))
        self.assertGreater(len(epochs), 20)
        self.assertTrue(all(e.training and e.x.shape == (1, 2, 100) for e in epochs))
        self.assertTrue(all(pattern.keys[e.phase_key] ==
                            e.edge_frame % cfg.refresh_rate for e in epochs))
        self.assertEqual(len(epochs), len({(e.stimulus_id, e.edge_frame) for e in epochs}))
        self.assertGreater(len({e.phase_key for e in epochs}), 10)

    def stream_transition(self, refresh, before, after, stage=TRAIN, repeats=1):
        cfg = Config(task_m=4, refresh_rate=refresh, bands=((5., 95.),),
                     eeg_channels=(0, 1), reference_channels=(2,)).validate()
        pattern = FrequencyPattern(cfg)
        n = 600 * repeats
        raw = np.random.default_rng(7).normal(size=(n, 9))
        meta = np.zeros((n, len(metadata_columns(4))))
        meta[:, LABEL] = 1
        meta[:, TRAIN_VALID] = 1
        meta[:, STAGE] = stage
        meta[:, SEGMENT] = 1
        meta[:, VALID] = 1
        meta[:, INTENSITY+6] = 1  # test_id
        frames = np.tile(np.r_[np.full(300, before), np.full(300, after)], repeats)
        meta[:, INTENSITY:INTENSITY+4] = [pattern.intensities(int(f)) for f in frames]
        meta[:, INTENSITY+4] = np.repeat(np.arange(1, repeats+1), 600)
        meta[:, INTENSITY+5] = frames
        stream, epochs = EpochStream(cfg), []
        for i in range(0, n, 10):
            epochs.extend(stream.feed(raw[i:i+10], meta[i:i+10]))
        return cfg, stream, epochs

    def test_same_frame_is_one_training_and_online_epoch(self):
        for stage in (TRAIN, ONLINE):
            cfg, stream, epochs = self.stream_transition(120, 39, 40, stage)
            self.assertEqual(len(epochs), 1)
            self.assertEqual(epochs[0].trigger_targets, (0, 3))
            self.assertEqual(stream.phase_mapping['merged_same_frame_rises'], 1)
            if stage == TRAIN:
                bank = EdgeModelBank(cfg)
                bank.collect(epochs[0])
                self.assertEqual(bank.counts.sum(), 1)
            else:
                self.assertTrue(epochs[0].online)

    def test_different_frames_on_same_eeg_sample_are_preserved(self):
        _, stream, epochs = self.stream_transition(600, 545, 550)
        self.assertEqual([e.edge_frame for e in epochs], [546, 550])
        self.assertEqual(epochs[0].edge_sample, epochs[1].edge_sample)
        self.assertNotEqual(epochs[0].phase_key, epochs[1].phase_key)
        self.assertEqual(stream.phase_mapping['different_frames_same_sample'], 1)

    def test_deduplication_resets_for_new_stimulus(self):
        _, _, epochs = self.stream_transition(120, 39, 40, repeats=2)
        self.assertEqual([(e.stimulus_id, e.edge_frame) for e in epochs], [(1, 40), (2, 40)])


if __name__ == "__main__":
    unittest.main()
