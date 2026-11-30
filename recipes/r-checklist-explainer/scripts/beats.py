"""The fixed beat order for r-checklist-explainer. Standard library only.

A checklist explainer is one talking-avatar reel. The effects run in this order,
each on its own slice of the avatar video. The last beat is the end card.
"""

# (fx name, catalog folder, needs a person matte)
BEATS = (
    ("progress_list", "e-progress-list", False),
    ("glass_widgets", "e-glass-widgets", False),
    ("comment_sheet", "e-comment-sheet", False),
    ("app_card", "e-app-card", False),
    ("studio_split", "e-studio-split", False),
    ("clone_wall", "e-clone-wall", True),
    ("limelight", "e-limelight", True),
    ("editor_timeline", "e-editor-timeline", False),
    ("backdrop_words", "e-backdrop-words", True),
    ("follow_button", "e-follow-button", False),
)

EFFECTS = tuple(row[0] for row in BEATS)


def windows(duration, count=None):
    """Equal slices of `duration` seconds, one per beat. The last slice is the end card."""
    n = count or len(BEATS)
    if duration <= 0 or n < 1:
        raise ValueError("duration must be positive")
    step = duration / float(n)
    out = []
    for i in range(n):
        start = round(i * step, 3)
        end = round(duration, 3) if i == n - 1 else round((i + 1) * step, 3)
        out.append((start, end))
    return out
