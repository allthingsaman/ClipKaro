"""Hook first (v2.18): a clip may open on its hook when the hook was said later than its setup.

When the best line of a topic comes after the talk that sets it up, a clip that starts at the setup opens
weakly, and a clip that starts at the hook loses the setup. A hook-first clip keeps both: it opens on the
hook, then plays the setup said before it, then the rest. The play order of a clip's "ranges" in clips.json
says which shape it is; there is nothing else to write:

    plain     every piece in the order it was said (as in v1.1)
    move      the hook (piece 1, at most HOOK_MAX s) comes from later and plays only at the front; the rest
              plays in the order said. Up to COLD_OPEN s this is the cold open ClipKaro always had.
    twice     the hook plays at the front and again in its own place: piece 1 lies inside a later piece.
              A reaction first, then what caused it (and the reaction again), is one of these.
    reorder   any other order: pieces put where they fit the story best

The owner's choices (10 Dec 2026): a short hook (SHORT_HOOK s or less) plays twice by default (settings.json
"short_hook": "once" plays it only at the front); for a longer hook the critic compares the clip played
once, played twice and in the normal order, blind, and the best wins (normal order wins a tie, and of two
hook-first versions that tie, the shorter); any order is allowed, and every reordered clip goes to the
three honesty judges; the jump back after the hook always gets the short flash and whoosh ("hook_jump_cue":
"long_jumps" shows only jumps of more than 20 s, as before). "hook_first": "off" in settings.json is the way
back: only the cold open of before (one line of about 5 s, played once).

Meaning checks: a clip played twice keeps every line in its own place, and a cold open is the rule ClipKaro
always had, so neither needs a judge. A longer move gets one judge (the viewer who then watches the full
video); a reordered clip gets all three (rules auditor, the speaker's advocate, the viewer).
"""
from . import common

HOOK_MAX = 15.0        # the longest hook that may be moved or played twice (s); longer is not a hook
SHORT_HOOK = 5.0       # a hook this long or shorter plays twice by default ("short_hook")
COLD_OPEN = 6.5        # a line moved to the front up to this long is the cold open of before: no judge
BACK_JUMP = 1.0        # a join that goes back in the video by more than this is a jump back (the cue)
TOUCH = 0.05           # pieces closer than this touch (one stretch)
MIN_PIECE = 0.5        # a piece left over when a hook is taken out of a stretch, shorter than this, goes
ROLES = ('auditor', 'advocate', 'viewer')
LABELS = {'plain': 'normal order', 'move': 'hook first, played once', 'twice': 'hook first, played twice',
          'reorder': 'own order'}


# ---------------------------------------------------------------- settings

def mode():
    """'auto' (hook-first clips allowed, the default) or 'off' (the cold open of before only)."""
    v = common.settings().get('hook_first', 'auto')
    return 'off' if v is False or str(v).strip().lower() in ('off', 'false', 'no', 'none') else 'auto'


def short_rule():
    """How a short hook plays: 'twice' (the default) or 'once'."""
    return 'once' if str(common.settings().get('short_hook', 'twice')).strip().lower() == 'once' else 'twice'


def cue_always():
    """True when every jump back in the video gets the flash and whoosh (the default)."""
    return mode() == 'auto' and str(common.settings().get('hook_jump_cue', 'always')).strip().lower() != 'long_jumps'


def shown_jump(gap):
    """Is a join shown with the short flash and whoosh? Jumps of more than JUMP_FLASH s, as before, and every
    jump back in the video (the join after a hook), unless "hook_jump_cue" is "long_jumps"."""
    return abs(gap) > common.JUMP_FLASH or (gap < -BACK_JUMP and cue_always())


# ---------------------------------------------------------------- shapes

def _r(ranges):
    return [[float(a), float(b)] for a, b in ranges or []]


def _len(r):
    return r[1] - r[0]


def _in_order(rs):
    return all(rs[i][1] <= rs[i + 1][0] + TOUCH for i in range(len(rs) - 1))


def _covers(outer, inner):
    return outer[0] <= inner[0] + TOUCH and inner[1] <= outer[1] + TOUCH


def _overlap(r1, r2):
    return min(r1[1], r2[1]) - max(r1[0], r2[0]) > TOUCH


def shape(ranges):
    """'plain', 'move', 'twice' or 'reorder' (see the top of this file)."""
    rs = _r(ranges)
    if len(rs) < 2 or _in_order(rs):
        return 'plain'
    hook, rest = rs[0], rs[1:]
    if _in_order(rest):
        if any(_covers(r, hook) for r in rest):
            return 'twice'
        if not any(_overlap(r, hook) for r in rest) and _len(hook) <= HOOK_MAX + 0.01:
            return 'move'
    return 'reorder'


def label(ranges):
    return LABELS[shape(ranges)]


def hook_first(ranges):
    return shape(ranges) != 'plain'


def span(ranges):
    """(first second, last second) of the clip in the video, whatever the play order."""
    rs = _r(ranges)
    return (min(a for a, _ in rs), max(b for _, b in rs)) if rs else (0.0, 0.0)


def story_start(ranges):
    """Index of the piece where the clip's story starts in the video: after the hook in a hook-first clip."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh == 'plain':
        return 0
    if sh in ('move', 'twice'):
        return 1
    return min(range(len(rs)), key=lambda i: rs[i][0])


def problems(ranges, how=None):
    """What is wrong with the play order of a clip's pieces ([] when nothing). how: 'auto' or 'off' (the
    rule before v2.18: in the order said, and one cold-open line of about 5 s may go first)."""
    how = how or mode()
    rs = _r(ranges)
    out = [f'piece {k} ({a:.2f}-{b:.2f}) is shorter than 0.3 s or ends before it starts'
           for k, (a, b) in enumerate(rs, 1) if b - a < 0.3]
    if out or len(rs) < 2:
        return out
    for i in range(len(rs)):
        for j in range(i + 1, len(rs)):
            if _overlap(rs[i], rs[j]) and not (i == 0 and _covers(rs[j], rs[0])):
                out.append(f'pieces {i + 1} and {j + 1} overlap: the same words would play twice (only the '
                           f'opening hook may play again, inside a later piece: its own place)')
    if sum(1 for r in rs[1:] if _covers(r, rs[0])) > 1:
        out.append('the opening hook plays again more than once: keep it in one later piece only')
    sh = shape(rs)
    if any(_covers(r, rs[0]) for r in rs[1:]) and _len(rs[0]) > HOOK_MAX + 0.01:
        out.append(f'the opening hook is {_len(rs[0]):.0f} s long: a hook that plays twice is at most '
                   f'{HOOK_MAX:.0f} s')
    if how == 'off' and sh != 'plain' and not (sh == 'move' and _len(rs[0]) <= COLD_OPEN + 0.01):
        out.append('pieces must play in the order they were said (one cold-open line of about 5 s may go '
                   'first): settings.json "hook_first" is "off"')
    return out


def judges(ranges):
    """The honesty judges a clip needs before it is cut: () for none, ('viewer',) or all three roles."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh in ('plain', 'twice'):
        return ()
    if sh == 'move':
        return () if _len(rs[0]) <= COLD_OPEN + 0.01 else ('viewer',)
    return ROLES


# ---------------------------------------------------------------- the other orders of a clip

def merge_touching(ranges):
    """The ranges in time order, touching or overlapping ones joined."""
    out = []
    for a, b in sorted(_r(ranges)):
        if out and a <= out[-1][1] + TOUCH:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def without(ranges, a, b):
    """The ranges, in their order, without the seconds a-b (a piece may split in two)."""
    out = []
    for x, y in _r(ranges):
        if b <= x or a >= y:
            out.append([x, y])
            continue
        if a - x >= MIN_PIECE:
            out.append([x, a])
        if y - b >= MIN_PIECE:
            out.append([b, y])
    return out


def plain_order(ranges):
    """The same clip in the order it was said (the hook in its own place only)."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh == 'plain':
        return rs
    if sh == 'twice':
        return rs[1:]
    return merge_touching(rs)


def once(ranges):
    """The hook played only at the front (a 'move'), or None when the clip has no single opening hook."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh == 'move':
        return rs
    if sh != 'twice':
        return None
    hook = rs[0]
    rest = []
    for r in rs[1:]:
        rest += without([r], *hook) if _covers(r, hook) else [r]
    return [hook] + rest if rest else None


def twice(ranges):
    """The hook played at the front and again in its own place, or None when the clip has no single hook."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh == 'twice':
        return rs
    if sh != 'move':
        return None
    return [rs[0]] + merge_touching(rs[1:] + [rs[0]])


def opened_on(ranges, a, b):
    """A plain clip opened on its line a-b (said later in it): the version the owner's rule asks for first
    (a short hook played twice, or once with "short_hook": "once"; a longer one twice, and the critic then
    compares all the orders)."""
    rs = _r(ranges)
    t = [[float(a), float(b)]] + rs
    if b - a <= SHORT_HOOK + 0.01 and short_rule() == 'once':
        return once(t) or t
    return t


def versions(ranges, rule=None):
    """The orders the critic compares for a hook-first idea: [(suffix, ranges)], the idea itself first (suffix
    ''). [] for a plain clip. A short hook comes in the owner's rule only (played twice, or once), a longer one
    played once and twice; a reordered clip as it is; and each of them next to its normal order ('~plain')."""
    rs = _r(ranges)
    sh = shape(rs)
    if sh == 'plain':
        return []
    plain = plain_order(rs)
    if sh == 'reorder':
        return [('', rs), ('~plain', plain)]
    rule = rule or short_rule()
    o, t = once(rs), twice(rs)
    if _len(rs[0]) <= SHORT_HOOK + 0.01:
        main = (t if rule == 'twice' else o) or rs
        return [('', main), ('~plain', plain)]
    out = [('', rs)]
    other = o if sh == 'twice' else t
    if other and other != rs:
        out.append(('~once' if sh == 'twice' else '~twice', other))
    return out + [('~plain', plain)]


def play_at(ranges, t, k):
    """The clip's own clock at video second t inside piece k (pieces in play order)."""
    rs = _r(ranges)
    return sum(_len(r) for r in rs[:k]) + (t - rs[k][0])


def repeat_at(ranges):
    """In a clip played twice: (clip second where the hook plays again, its length), else None."""
    rs = _r(ranges)
    if shape(rs) != 'twice':
        return None
    hook = rs[0]
    k = next(i for i in range(1, len(rs)) if _covers(rs[i], hook))
    return play_at(rs, max(hook[0], rs[k][0]), k), _len(hook)
