# reelcrew/critic_rubric.py
from dataclasses import dataclass

@dataclass(frozen=True)
class Dimension:
    key: str
    weight: float
    anchors: dict[int, str]

RUBRIC = [
    Dimension("subject_fidelity", 0.30, {
        1: "wrong subject or unrecognizable",
        2: "right category, wrong specifics (age, clothing, object)",
        3: "recognizable but drifted in one major attribute",
        4: "matches intent with minor drift",
        5: "matches intent exactly",
    }),
    Dimension("action_realization", 0.25, {
        1: "action absent or opposite",
        2: "action implied but not completed",
        3: "action readable but timing or physics off",
        4: "action clear with minor timing issues",
        5: "action exactly as described, correct physics",
    }),
    Dimension("camera_adherence", 0.15, {
        1: "no camera move or wrong move",
        2: "move present but unstable or wrong direction",
        3: "move present, slightly off pace or framing",
        4: "move matches size/angle/move with minor drift",
        5: "camera grammar exactly as specified",
    }),
    Dimension("style_match", 0.15, {
        1: "style absent (default AI look)",
        2: "partially matches palette or lighting",
        3: "recognizable style but inconsistent",
        4: "matches style bible with minor drift",
        5: "matches style bible and reference frames",
    }),
    Dimension("temporal_stability", 0.10, {
        1: "morphing, flicker, warping throughout",
        2: "frequent artifacts",
        3: "occasional flicker or drift",
        4: "stable with one minor artifact",
        5: "stable across all frames",
    }),
    Dimension("audio_sync", 0.05, {
        1: "dialogue absent or unintelligible",
        2: "dialogue present but unsynced",
        3: "sync roughly right, drift in last third",
        4: "sync good with minor drift",
        5: "sync and lip movement match throughout",
    }),
]

# Hard gates: a shot cannot pass regardless of weighted total.
GATES = {
    "subject_fidelity": 3,        # must be >= 3/5
    "temporal_stability": 2,      # must be >= 2/5
}
PASS_THRESHOLD = 0.72
NEAR_MISS_THRESHOLD = 0.45       # below this, do not attempt revision

def weighted_score(scores: dict[str, int]) -> float:
    total = sum(d.weight for d in RUBRIC)
    return sum(d.weight * (scores[d.key] / 5.0) for d in RUBRIC) / total

def passes(scores: dict[str, int]) -> bool:
    if weighted_score(scores) < PASS_THRESHOLD:
        return False
    return all(scores[k] >= v for k, v in GATES.items())
