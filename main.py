from cabo_ai import CaboEVAgent, CaboObservation
from cabo_engine import CaboGameEngine
from cabo_loader import CaboLoader
from cabo_utils import CaboUtils


def prompt_human_action(obs: CaboObservation, game: CaboGameEngine) -> dict:
  hand_str = "  ".join(
      f"[{i}]:{int(r)}" if r >= 0 else f"[{i}]:?"
      for i, r in enumerate(obs.known_hand)
  )
  print(f"  Your hand: {hand_str}")
  print(
      f"  Discard top: {obs.discard_top} | Deck remaining: {obs.deck_remaining}"
  )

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
      if game.deck.cards:
        drawn_card = game.deck.cards[-1]
        print(
            f"  Drawn card: {drawn_card.value} of {drawn_card.suit}"
            f" ({drawn_card})"
        )
      idx = CaboUtils.get_valid_integer(
          f"  Replace hand index (0-{len(obs.known_hand) - 1}): ",
          0,
          len(obs.known_hand) - 1,
      )
      return {"type": "draw_deck", "replace_index": idx}

    print("  Invalid choice. Enter c, t, or d.")


def main():
  print("==================================")
  print("         CABO SIMULATOR           ")
  print("==================================")

  load_choice = CaboUtils.validate_choice(
      "Do you want to load a saved game? (y/n): ", ["y", "n"]
  )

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
  else:
    print("\n[1] Initializing Cabo Simulator...")
    num_players = CaboUtils.get_valid_integer(
        "Enter the number of players (2-4): ", 2, 4
    )
    game = CaboGameEngine(num_players=num_players)
    game.setup_game()
    print(CaboLoader.save_game(game))

  print("[2] Displaying initial game state...")
  print("Game Setup Complete!")

  print("\n[3] Starting game loop...", flush=True)
  ai_agent = CaboEVAgent()
  # P1 (player_id=0) is human; P2..P4 (player_id>=1) are AI
  ai_player_ids = set(range(1, game.num_players))

  max_turns = 200
  while not game.game_over and game.turn_count < max_turns:
    current_id = game.current_player_index
    obs: CaboObservation = game.get_observation(current_id)

    if current_id in ai_player_ids:
      action = ai_agent.choose_action(obs)
    else:
      print(
          f"\nTurn {game.turn_count + 1} | P{current_id + 1} (You) |"
          f" deck={len(game.deck.cards)}",
          flush=True,
      )
      action = prompt_human_action(obs, game)

    print(
        f"Turn {game.turn_count + 1} | P{current_id + 1} |"
        f" deck={len(game.deck.cards)} | action={action['type']}",
        flush=True,
    )
    game.apply_action(current_id, action)

    if current_id == 0 and action["type"] in ("draw_deck", "take_discard"):
        idx = action["replace_index"]
        updated_obs = game.get_observation(current_id)
        if idx < len(updated_obs.known_hand) and updated_obs.known_hand[idx] >= 0:
            print(f"  -> Slot [{idx}] is now showing rank {int(updated_obs.known_hand[idx])}.")
        else:
            print(f"  -> Swapped into slot [{idx}] (face-down in engine).")
      
    if len(game.deck.cards) == 0 and game.cabo_caller is None:
      print(
          "\n[!] Deck exhausted before Cabo was called. Ending simulation.",
          flush=True,
      )
      game.game_over = True

  if not game.game_over:
    print(
        f"\n[!] Reached safety limit ({max_turns} turns). Ending simulation.",
        flush=True,
    )

  results = game.get_game_results() 
  print("\n=== Game Over ===", flush=True)
  print(results, flush=True)

if __name__ == "__main__":
  main()