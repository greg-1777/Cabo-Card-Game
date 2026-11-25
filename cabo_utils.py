class CaboUtils: 

    @staticmethod
    def get_valid_integer(prompt, min_val, max_val): 
        while True: 
            try: 
                value = int(input(prompt)) 
                if min_val <= value <= max_val: 
                    return value 
                print(f"Please enter a value between {min_val} and {max_val}")
            except ValueError:  
                print("Invalid input. Please enter a valid integer")  

    @staticmethod
    def format_card(card): 
        if card is None: 
            return "[Empty]" 
        if card.is_face_up: 
            return f"[{card.value} of {card.suit}]" 
        else: 
            return "[ ? ]" 

    @staticmethod
    def validate_choice(prompt, valid_options): 
        while True: 
            choice = input(prompt).strip() 
            if choice in valid_options: 
                return choice 
            print(f"Invalid choice. Choose from {', '.join(valid_options)}")
