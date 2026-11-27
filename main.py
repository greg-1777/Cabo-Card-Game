from cabo_ai import CaboEVAgent, CaboObservation
from cabo_engine import CaboGameEngine, Card
from cabo_loader import CaboLoader
from cabo_tutorial import run_tutorial
from cabo_utils import CaboUtils


def _card_label(card: Card | None) -> str:
    if card is None:
        return "Unknown"
    suit_map = {
        "H": "Hearts",
        "D": "Diamonds",
        "C": "Clubs",
        "S": "Spades",
    }
    val_map = {
        "A": "Ace",
        "1": "Ace",
        "J": "Jack",
        "11": "Jack",
        "Q": "Queen",
        "12": "Queen",
        "K": "King",
        "13": "King",
    }
    suit_name = suit_map.get(str(card.suit)[0].upper(), str(card.suit))
    val_name = val_map.get(str(card.value), str(card.value))
    return f"{val_name} of {suit_name} ({card}) [{card.points} pts]"


def _rank_label(rank_idx: int) -> str:
    rank_names = {
        0: "A",
        1: "2",
        2: "3",
        3: "4",
        4: "5",
        5: "6",
        6: "7",
        7: "8",
        8: "9",
        9: "10",
        10: "J",
        11: "Q",
        12: "K",
    }
    return rank_names.get(rank_idx, str(rank_idx))


def _print_in_game_tip(
    obs: CaboObservation, ai_agent: CaboEVAgent, show_tips: bool
) -> None:
    if not show_tips:
        return
    _, pmf = ai_agent.unseen_pmf(obs)
    ev_card = ai_agent.expected_card_value(pmf)
    hand_est = ai_agent.estimated_hand_values(obs, ev_card)
    expected_total = float(hand_est.sum()) if hand_est.size > 0 else 0.0
    worst_idx = int(hand_est.argmax()) if hand_est.size > 0 else 0
    worst_val = float(hand_est[worst_idx]) if hand_est.size > 0 else ev_card
    draw_gain = ai_agent.expected_draw_gain(pmf, worst_val)

    print(
        f"  [Tip] E[unseen card]={ev_card:.2f} | "
        f"Est. hand total={expected_total:.1f}"
        f" (threshold ~{obs.cabo_threshold:.1f}) | Worst slot [{worst_idx}]"
        f" (~{worst_val:.1f}), E[draw gain]={draw_gain:.2f}"
    )


def _prompt_initial_peek(game: CaboGameEngine, player_id: int = 0) -> None:
    hand = game.players_hands.get(player_id, [])
    if len(hand) < 2:
        return
    max_idx = len(hand) - 1
    print(
        f"\nStarting peek: choose 2 distinct hand slots (0-{max_idx}) "
        f"to look at."
    )
    first_idx = CaboUtils.get_valid_integer(
        f"  First card index to peek (0-{max_idx}): ", 0, max_idx
    )
    while True:
        second_idx = CaboUtils.get_valid_integer(
            f"  Second card index to peek (0-{max_idx}, "
            f"different from {first_idx}): ",
            0,
            max_idx,
        )
        if second_idx != first_idx:
            break
        print(f"  Please choose a different slot from [{first_idx}].")

    game.set_initial_peek(player_id, [first_idx, second_idx])
    print(
        f"  Peeked [{first_idx}]: {_card_label(hand[first_idx])} | "
        f"[{second_idx}]: {_card_label(hand[second_idx])}"
    )


def _prompt_power_targets(
    game: CaboGameEngine, player_id: int, rank_idx: int
) -> dict:
    own_hand = game.players_hands[player_id]
    opp_ids = [pid for pid in range(game.num_players) if pid != player_id]

    # 7 or 8: Peek own card
    if rank_idx in (6, 7):
        own_idx = CaboUtils.get_valid_integer(
            f"  Peek own hand index (0-{len(own_hand) - 1}): ",
            0,
            len(own_hand) - 1,
        )
        return {"use_power": True, "target_own_index": own_idx}

    # 9 or 10: Spy opponent card
    if rank_idx in (8, 9):
        opp_id = (
            opp_ids[0]
            if len(opp_ids) == 1
            else CaboUtils.get_valid_integer(
                f"  Spy which player ({', '.join(str(p + 1) for p in opp_ids)}): ",
                1,
                game.num_players,
            )
            - 1
        )
        if opp_id == player_id or opp_id not in game.players_hands:
            opp_id = opp_ids[0]
        opp_hand = game.players_hands[opp_id]
        opp_idx = CaboUtils.get_valid_integer(
            f"  Spy P{opp_id + 1} hand index (0-{len(opp_hand) - 1}): ",
            0,
            len(opp_hand) - 1,
        )
        return {
            "use_power": True,
            "target_opp_id": opp_id,
            "target_opp_index": opp_idx,
        }

    # J or Q: Swap own card with opponent card
    own_idx = CaboUtils.get_valid_integer(
        f"  Your hand index to swap (0-{len(own_hand) - 1}): ",
        0,
        len(own_hand) - 1,
    )
    opp_id = (
        opp_ids[0]
        if len(opp_ids) == 1
        else CaboUtils.get_valid_integer(
            f"  Swap with player ({', '.join(str(p + 1) for p in opp_ids)}): ",
            1,
            game.num_players,
        )
        - 1
    )
    if opp_id == player_id or opp_id not in game.players_hands:
        opp_id = opp_ids[0]
    opp_hand = game.players_hands[opp_id]
    opp_idx = CaboUtils.get_valid_integer(
        f"  P{opp_id + 1} hand index to swap (0-{len(opp_hand) - 1}): ",
        0,
        len(opp_hand) - 1,
    )
    return {
        "use_power": True,
        "target_own_index": own_idx,
        "target_opp_id": opp_id,
        "target_opp_index": opp_idx,
    }


def prompt_human_action(
    obs: CaboObservation,
    game: CaboGameEngine,
    ai_agent: CaboEVAgent,
    show_tips: bool,
    spied_intel: dict[tuple[int, int], str],
) -> dict:
    hand_str = "  ".join(
        f"[{i}]:{_rank_label(int(r))}" if r >= 0 else f"[{i}]:?"
        for i, r in enumerate(obs.known_hand)
    )
    top_discard_card = game.get_top_discard_card()
    discard_label = (
        _card_label(top_discard_card)
        if top_discard_card is not None
        else str(obs.discard_top)
    )
    print(f"  Your hand: {hand_str}")
    print(
        f"  Discard top: {discard_label} | Deck remaining: {obs.deck_remaining}"
    )
    if spied_intel:
        intel_str = " | ".join(
            f"P{opp_id + 1} [{slot}] = {label}"
            for (opp_id, slot), label in sorted(spied_intel.items())
        )
        print(f"  Known spied cards: {intel_str}")
    _print_in_game_tip(obs, ai_agent, show_tips)

    while True:
        choice = (
            input("  Action - (c)all cabo, (t)ake discard, (d)raw deck: ")
            .strip()
            .lower()
        )
        if choice in ("c", "call_cabo"):
            return {"type": "call_cabo"}

        if choice in ("t", "take_discard"):
            if obs.discard_top is None:
                print("  Discard pile is empty.")
                continue
            idx = CaboUtils.get_valid_integer(
                f"  Replace hand index (0-{len(obs.known_hand) - 1}): ",
                0,
                len(obs.known_hand) - 1,
            )
            return {"type": "take_discard", "replace_index": idx}

        if choice in ("d", "draw_deck"):
            if len(obs.known_hand) == 0:
                return {"type": "call_cabo"}

            drawn_card = game.deck.cards[-1] if game.deck.cards else None
            if drawn_card is not None:
                rank_idx = game._card_to_rank_index(drawn_card)
                print(f"  Drawn card: {_card_label(drawn_card)}")
                if game._is_power_card(drawn_card):
                    power_names = {
                        6: "Peek own card",
                        7: "Peek own card",
                        8: "Spy opponent card",
                        9: "Spy opponent card",
                        10: "Swap own & opponent card",
                        11: "Swap own & opponent card",
                    }
                    mode = CaboUtils.validate_choice(
                        f"  Power card ({power_names[rank_idx]}): "
                        f"(u)se power or (s)wap into hand? ",
                        ["u", "s"],
                    )
                    if mode == "u":
                        targets = _prompt_power_targets(
                            game, game.current_player_index, rank_idx
                        )
                        return {"type": "draw_deck", **targets}
                else:
                    mode = CaboUtils.validate_choice(
                        "  (s)wap into hand or (d)iscard drawn card? ",
                        ["s", "d"],
                    )
                    if mode == "d":
                        return {
                            "type": "draw_deck",
                            "discard_drawn": True,
                            "use_power": False,
                        }

            idx = CaboUtils.get_valid_integer(
                f"  Replace hand index (0-{len(obs.known_hand) - 1}): ",
                0,
                len(obs.known_hand) - 1,
            )
            return {
                "type": "draw_deck",
                "replace_index": idx,
                "use_power": False,
            }

        print("  Invalid choice. Enter c, t, or d.")


def _build_ai_action(
    game: CaboGameEngine,
    obs: CaboObservation,
    ai_agent: CaboEVAgent,
    player_id: int,
) -> dict:
    action = ai_agent.choose_action(obs)
    if action["type"] == "draw_deck" and game.deck.cards:
        top_card = game.deck.cards[-1]
        if game._is_power_card(top_card):
            rank_idx = game._card_to_rank_index(top_card)
            power_choice = ai_agent.choose_power_action(
                obs, drawn_rank_idx=rank_idx, agent_id=player_id
            )
            action.update(power_choice)
    return action


def main():
    print("==================================")
    print("         CABO SIMULATOR           ")
    print("==================================")
    print("[1] Play Game")
    print("[2] Tutorial / Walkthrough")
    menu_choice = CaboUtils.validate_choice(
        "Select an option (1/2): ", ["1", "2"]
    )

    if menu_choice == "2":
        run_tutorial()
        return

    tips_choice = CaboUtils.validate_choice(
        "Enable live in-game EV tips? (y/n): ", ["y", "n"]
    )
    show_tips = tips_choice == "y"

    load_choice = CaboUtils.validate_choice(
        "Do you want to load a saved game? (y/n): ", ["y", "n"]
    )

    is_new_game = False
    if load_choice == "y":
        game = CaboLoader.load_game()
        if isinstance(game, CaboGameEngine):
            print("\n[!] Game successfully loaded from file")
        else:
            print(f"\n[!] {game}. Starting a new game instead.")
            num_players = CaboUtils.get_valid_integer(
                "Enter the number of players (2-4): ", 2, 4
            )
            game = CaboGameEngine(num_players=num_players)
            game.setup_game()
            is_new_game = True
    else:
        print("\n[1] Initializing Cabo Simulator...")
        num_players = CaboUtils.get_valid_integer(
            "Enter the number of players (2-4): ", 2, 4
        )
        game = CaboGameEngine(num_players=num_players)
        game.setup_game()
        is_new_game = True

    if is_new_game:
        _prompt_initial_peek(game, player_id=0)
        print(CaboLoader.save_game(game))

    print("[2] Displaying initial game state...")
    print("Game Setup Complete!")

    print("\n[3] Starting game loop...", flush=True)
    ai_agent = CaboEVAgent()
    ai_player_ids = set(range(1, game.num_players))
    spied_intel: dict[tuple[int, int], str] = {}

    max_turns = 200
    while not game.game_over and game.turn_count < max_turns:
        current_id = game.current_player_index
        obs: CaboObservation = game.get_observation(current_id)

        if current_id in ai_player_ids:
            action = _build_ai_action(game, obs, ai_agent, current_id)
        else:
            print(
                f"\nTurn {game.turn_count + 1} | P{current_id + 1} (You) |"
                f" deck={len(game.deck.cards)}",
                flush=True,
            )
            action = prompt_human_action(
                obs, game, ai_agent, show_tips, spied_intel
            )

        print(
            f"Turn {game.turn_count + 1} | P{current_id + 1} |"
            f" deck={len(game.deck.cards)} | action={action['type']}",
            flush=True,
        )
        game.apply_action(current_id, action)

        # Clear stale spy intel if a Swap touched that opponent slot
        if action.get("use_power") and action.get("target_opp_id") is not None:
            opp_id = action["target_opp_id"]
            opp_idx = action.get("target_opp_index", 0)
            if action.get("target_own_index") is not None:
                spied_intel.pop((opp_id, opp_idx), None)

        if current_id == 0 and action["type"] in (
            "draw_deck",
            "take_discard",
        ):
            if action.get("use_power"):
                opp_id = action.get("target_opp_id")
                opp_idx = action.get("target_opp_index")
                if (
                    opp_id is not None
                    and opp_idx is not None
                    and action.get("target_own_index") is None
                    and opp_id in game.players_hands
                    and 0 <= opp_idx < len(game.players_hands[opp_id])
                ):
                    spied_card = game.players_hands[opp_id][opp_idx]
                    label = _card_label(spied_card)
                    spied_intel[(opp_id, opp_idx)] = label
                    print(
                        f"  -> Spy saved: P{opp_id + 1} "
                        f"slot [{opp_idx}] is {label}."
                    )
                else:
                    print("  -> Power activated.")
            elif action.get("discard_drawn"):
                print("  -> Discarded drawn card.")
            elif action.get("replace_index") is not None:
                idx = action["replace_index"]
                updated_obs = game.get_observation(current_id)
                if (
                    idx < len(updated_obs.known_hand)
                    and updated_obs.known_hand[idx] >= 0
                ):
                    print(
                        f"  -> Slot [{idx}] is now showing"
                        f" {_rank_label(int(updated_obs.known_hand[idx]))}."
                    )
                else:
                    print(
                        f"  -> Swapped into slot [{idx}] (face-down in engine)."
                    )

        if len(game.deck.cards) == 0 and game.cabo_caller is None:
            print(
                "\n[!] Deck exhausted before Cabo was called. "
                "Ending simulation.",
                flush=True,
            )
            game.game_over = True

    if not game.game_over:
        print(
            f"\n[!] Reached safety limit ({max_turns} turns). "
            f"Ending simulation.",
            flush=True,
        )

    results = game.get_game_results()
    print("\n=== Game Over ===", flush=True)
    print(results, flush=True)


if __name__ == "__main__":
    main()