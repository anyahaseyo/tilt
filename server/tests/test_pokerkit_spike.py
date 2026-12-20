"""Phase 0 spike: prove pokerkit handles side pots, split pots and chip conservation.

Hole and board cards are dealt by hand so the outcomes are deterministic.
"""

from pokerkit import Automation, Mode, NoLimitTexasHoldem

AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    Automation.RUNOUT_COUNT_SELECTION,
    Automation.HOLE_CARDS_SHOWING_OR_MUCKING,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
)

BOARD = ["3h8c9d", "Jc", "4s"]  # rainbow-ish, no straight or flush possible below


def new_state(stacks, blinds=(5, 10)):
    return NoLimitTexasHoldem.create_state(
        AUTOMATIONS,
        True,  # ante trimming
        0,  # antes
        blinds,
        blinds[1],  # min bet
        stacks,
        len(stacks),
        mode=Mode.CASH_GAME,
    )


def everyone_all_in(state):
    while state.actor_index is not None:
        if state.can_complete_bet_or_raise_to():
            state.complete_bet_or_raise_to(
                state.max_completion_betting_or_raising_to_amount
            )
        else:
            state.check_or_call()


def deal_board(state, board=BOARD):
    for cards in board:
        state.burn_card("??")  # unknown burn card, keeps the test deck deterministic
        state.deal_board(cards)


def play_all_in(stacks, holes, board=BOARD):
    state = new_state(stacks)
    for hole in holes:
        state.deal_hole(hole)
    everyone_all_in(state)
    deal_board(state, board)
    assert not state.status, "hand should be over"
    return state


def test_four_way_all_in_two_side_pots():
    # Seat 0 short with AA, seat 1 KK, seat 2 QQ, seat 3 covers everyone with junk.
    # Main pot 4x100=400 -> seat 0
    # Side pot 1: 3x100=300 -> seat 1
    # Side pot 2: 2x100=200 -> seat 2
    # Seat 3's last 100 is uncalled and comes back.
    stacks = (100, 200, 300, 400)
    state = play_all_in(stacks, ["AsAh", "KsKh", "QsQh", "2c7d"])
    assert list(state.stacks) == [400, 300, 200, 100]


def test_three_way_all_in_short_stack_wins_main_only():
    stacks = (100, 300, 500)
    state = play_all_in(stacks, ["AsAh", "KsKh", "2c7d"])
    # Main 300 -> seat 0, side 400 -> seat 1, seat 2 gets 200 uncalled back.
    assert list(state.stacks) == [300, 400, 200]


def test_split_pot_between_identical_hands():
    stacks = (200, 200, 200)
    # Seats 0 and 1 both hold AK offsuit; seat 2 loses.
    state = play_all_in(stacks, ["AsKd", "AhKc", "2c7d"])
    assert list(state.stacks) == [300, 300, 0]


def test_big_stack_wins_everything():
    stacks = (100, 200, 300, 400)
    state = play_all_in(stacks, ["2c7d", "2d6c", "5c6h", "AsAh"])
    assert list(state.stacks) == [0, 0, 0, 1000]


def test_chips_conserved_across_outcomes():
    for holes in (
        ["AsAh", "KsKh", "QsQh", "2c7d"],
        ["2c7d", "AsAh", "KsKh", "QsQh"],
        ["QsQh", "2c7d", "AsAh", "KsKh"],
    ):
        stacks = (150, 250, 350, 450)
        state = play_all_in(stacks, holes)
        assert sum(state.stacks) == sum(stacks)


def test_heads_up_fold_returns_pot_to_raiser():
    state = new_state((1000, 1000))
    state.deal_hole("AsAh")
    state.deal_hole("2c7d")
    state.complete_bet_or_raise_to(30)
    state.fold()
    assert not state.status
    assert sum(state.stacks) == 2000
    assert sorted(state.stacks) == [990, 1010]
