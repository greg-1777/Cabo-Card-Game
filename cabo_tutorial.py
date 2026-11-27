PLAYER_NAME = "You"
AI_NAME = "AI"

PLAYER_HAND = ["5H", "9S", "QD", "KC"]
AI_HAND = ["3C", "8D", "7H", "JS"]
AI_INITIAL_VISIBLE = [1, 3]
TUTORIAL_DECK = ["6C", "2H", "10S", "4D"]
TUTORIAL_DISCARD = ["4S"]
AI_ACTIONS = [2, 0, 3, 1]


def card_points(card: str) -> int:
    rank = card[:-1]
    suit = card[-1]
    if rank == "A":
        return 1
    if rank == "J":
        return 11
    if rank == "Q":
        return 12
    if rank == "K":
        return -1 if suit in ("C", "S") else 13
    return min(int(rank), 10)


def display_card(card: str, visible: bool = True) -> str:
    return card if visible else "???"


def display_game(state: dict) -> None:
    print("\n" + "=" * 40)
    print("             CABO TUTORIAL")
    print("=" * 40)

    print("\nYOUR HAND:")
    for i, card in enumerate(state["player_hand"]):
        visible = i in state["player_visible"]
        print(f"  [{i}] {display_card(card, visible)}")

    print("\nAI HAND:")
    for i, card in enumerate(state["ai_hand"]):
        visible = i in state["ai_visible"]
        print(f"  [{i}] {display_card(card, visible)}")

    print(
        "\nDiscard pile:",
        state["discard"][-1] if state["discard"] else "Empty",
    )
    print("Cards remaining in deck:", len(state["deck"]))
    print("=" * 40)


def select_initial_cards(state: dict) -> None:
    print("\n========== INITIAL CARD SELECTION ==========")
    print("You have received four face-down cards.")
    print("You may inspect TWO cards, one at a time.")

    state["player_visible"] = set()

    for peek_number in range(1, 3):
        print("\nYour current hand:")
        for i, card in enumerate(state["player_hand"]):
            if i in state["player_visible"]:
                print(f"  [{i}] {card}")
            else:
                print(f"  [{i}] ???")

        while True:
            try:
                position = int(
                    input(f"\nChoose card #{peek_number} to inspect (0-3): ")
                )
                if position not in range(4):
                    print("Please choose a position between 0 and 3.")
                    continue
                if position in state["player_visible"]:
                    print("You have already inspected that card.")
                    continue
                break
            except ValueError:
                print("Please enter a valid number.")

        state["player_visible"].add(position)
        print(f"\nYou peek at position [{position}].")
        print(f"Your card is: {state['player_hand'][position]}")
        input("\nPress ENTER to continue...")

    state["ai_visible"] = set(AI_INITIAL_VISIBLE)
    print("\n========== SELECTION COMPLETE ==========")
    print("You have inspected two cards.")
    print("The AI has also inspected its two predetermined cards.")


def draw_from_deck(
    state: dict, player: list[str], index: int | None = None
) -> bool:
    if not state["deck"]:
        print("The deck is empty!")
        return False

    drawn_card = state["deck"].pop(0)

    if index is None:
        state["discard"].append(drawn_card)
        if player is state["player_hand"]:
            print(f"You discarded {drawn_card}.")
        return True

    old_card = player[index]
    state["discard"].append(old_card)
    player[index] = drawn_card

    if player is state["player_hand"]:
        state["player_visible"].discard(index)
        print(f"You replaced position {index} ({old_card}) with {drawn_card}.")
    else:
        state["ai_visible"].discard(index)
    return True


def draw_from_discard(state: dict, player: list[str], index: int) -> bool:
    if not state["discard"]:
        print("The discard pile is empty!")
        return False

    drawn_card = state["discard"].pop()
    old_card = player[index]
    state["discard"].append(old_card)
    player[index] = drawn_card

    if player is state["player_hand"]:
        state["player_visible"].discard(index)
        print(f"You took the discard card and replaced position {index}.")
    else:
        state["ai_visible"].discard(index)
    return True


def calculate_hand(hand: list[str]) -> int:
    return sum(card_points(card) for card in hand)


def reveal_hands(state: dict) -> None:
    print("\nFINAL HANDS:")
    for name, hand in [
        (PLAYER_NAME, state["player_hand"]),
        (AI_NAME, state["ai_hand"]),
    ]:
        print(f"\n{name}:")
        for i, card in enumerate(hand):
            print(f"  [{i}] {card}")
        print("Total:", calculate_hand(hand))


def reset_tutorial() -> dict:
    return {
        "player_hand": PLAYER_HAND.copy(),
        "ai_hand": AI_HAND.copy(),
        "player_visible": set(),
        "ai_visible": set(),
        "deck": TUTORIAL_DECK.copy(),
        "discard": TUTORIAL_DISCARD.copy(),
        "ai_actions": AI_ACTIONS.copy(),
        "ai_turn": 0,
        "cabo_called": False,
        "game_over": False,
    }


def run_tutorial() -> None:
    state = reset_tutorial()

    print("WELCOME TO CABO!")
    print("Your objective is to finish with the lowest score.")
    input("\nPress ENTER to receive your cards...")

    select_initial_cards(state)
    input("\nPress ENTER to start the game...")

    while not state["game_over"]:
        display_game(state)

        print("\nWHAT WOULD YOU LIKE TO DO?")
        print("  (c)all cabo, (t)ake discard, (d)raw deck")
        print("========================================")
        print("Here is the UI, for the purposes of the tutorial,")
        print("you will be able to see the hand of the AI.")
        print("There are 4 main things to pay attention to:")
        print(
            "Your hand, the hand of other players, the discard pile, and the"
            " remaining cards."
        )

        choice = input("\nChoose an action (c/t/d): ").strip().lower()

        if choice in ("d", "draw_deck"):
            if not state["deck"]:
                print("The deck is empty!")
                continue

            drawn_card = state["deck"][0]
            print(f"\nYou drew: {drawn_card}")
            sub_choice = (
                input("  (r)eplace a card in your hand or (d)iscard this card? ")
                .strip()
                .lower()
            )

            if sub_choice in ("d", "discard"):
                draw_from_deck(state, state["player_hand"], index=None)
            elif sub_choice in ("r", "replace"):
                try:
                    index = int(
                        input("Which card position do you want to replace "
                              ""
                              "(0-3)? ")
                    )
                except ValueError:
                    print("Invalid position.")
                    continue
                if index not in range(4):
                    print("Invalid position.")
                    continue
                draw_from_deck(state, state["player_hand"], index=index)
            else:
                print("Invalid choice. Enter r or d.")
                continue

        elif choice in ("t", "take_discard"):
            try:
                index = int(
                    input("Which card position do you want to replace (0-3)? ")
                )
            except ValueError:
                print("Invalid position.")
                continue
            if index not in range(4):
                print("Invalid position.")
                continue
            if not draw_from_discard(state, state["player_hand"], index):
                continue

        elif choice in ("c", "call_cabo"):
            print("\nYou called CABO!")
            state["cabo_called"] = True

        else:
            print("Invalid choice. Enter c, t, or d.")
            continue

        ai_index = state["ai_actions"][state["ai_turn"] % len(state["ai_actions"])]
        state["ai_turn"] += 1

        if state["deck"]:
            print("\nAI is taking its turn...")
            draw_from_deck(state, state["ai_hand"], ai_index)

        if state["cabo_called"]:
            print("\nThe final round is over!")
            state["game_over"] = True
        elif not state["deck"]:
            print("\nThe deck is empty. Ending tutorial game.")
            state["game_over"] = True

    reveal_hands(state)

    player_score = calculate_hand(state["player_hand"])
    ai_score = calculate_hand(state["ai_hand"])

    print("\n========== RESULTS ==========")
    print("Your score:", player_score)
    print("AI score:", ai_score)

    if player_score < ai_score:
        print("You win!")
    elif player_score > ai_score:
        print("AI wins!")
    else:
        print("It's a tie!")


if __name__ == "__main__":
    run_tutorial()