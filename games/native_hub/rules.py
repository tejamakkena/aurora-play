"""How-to-play data for every game in the native hub.

This is the single source of truth for the rules interstitial: the
``game_started`` broadcast carries ``rules_for(room.game_id)`` to the TV
and to every phone, and both clients render the same payload. Nothing here
is user-generated, so the text must stay emoji-free (the repo's no-emoji CI
gate scans the clients, and parity keeps this file honest too).

Payload shape per game id::

    {
        "gameID": "trivia",
        "title": "Trivia",
        "objective": "one or two lines",
        "rules": ["3 to 6 bullets"],
        "controls": "how the player drives it",
    }

``rules_for`` falls back to a generic entry for ids with no entry (for
example an id the Swift app knows about that still runs on
``PlaceholderEngine``), so the payload is never missing.
"""

RULES: dict[str, dict] = {
    # ---- Originals -----------------------------------------------------
    "trivia": {
        "title": "Trivia",
        "objective": "Win the quiz show: score big, then reach the top of the Final Climb.",
        "rules": [
            "Vote for a category door on your phone before each round.",
            "The Brain Teasers door swaps facts for puzzles: sequences, quick maths, logic and word games.",
            "Every second question, throw a power at a rival (Freeze, Scramble or Fog) or raise a Shield.",
            "Right answers score 500 points plus up to 500 more for speed.",
            "In the Final Climb, right answers climb a rung and wrong ones slip one.",
            "First to the top of the tower wins the show.",
        ],
        "controls": "Tap doors, powers and answers on your phone.",
    },
    "poker": {
        "title": "Poker",
        "objective": "Win the most chips across the dealt hands.",
        "rules": [
            "Your two cards stay secret on your phone; the table is on the TV.",
            "Check, call, raise or fold on each betting round.",
            "The best five-card hand at showdown takes the pot.",
            "All in with fewer chips? You can win only as much from each player as you put in.",
            "The most chips after the final hand wins.",
        ],
        "controls": "Set your bet on your phone, then fold, call or raise.",
    },
    "tambola": {
        "title": "Tambola",
        "objective": "Claim prizes before anyone else.",
        "rules": [
            "Your ticket is on your phone; numbers are called on the TV.",
            "Tap a number on your ticket the moment it is called.",
            "Early Five, the three lines, and the full house each pay a prize.",
            "Call your claim quickly -- ties go to the first claim.",
        ],
        "controls": "Tap numbers on your ticket.",
    },
    "mafia": {
        "title": "Mafia",
        "objective": "Mafia: outlast the village. Villagers: find the Mafia.",
        "rules": [
            "Your role is secret on your phone. Never show it.",
            "At night the Mafia picks a target, the Doctor saves one player (never the same one two nights running) and the Sheriff checks one.",
            "By day everyone argues out loud, then votes one player out. A tie spares everybody.",
            "Voted out? You are a ghost: bet on who goes next and send reactions to the TV.",
            "The Mafia wins once they match the villagers. The village wins by voting every Mafia out.",
        ],
        "controls": "Tap players on your phone to pick or vote.",
    },
    "heist": {
        "title": "Heist",
        "objective": "Thieves: reach the vault and get back out. Guard: catch them on camera.",
        "rules": [
            "One player is the Guard. Everyone else is a thief who starts at an exit.",
            "Each round the Guard secretly switches on up to two cameras, then every thief moves one step.",
            "The cameras light up on the TV once everyone has moved. A thief standing in view is caught.",
            "A camera that was on has to rest for a round, so watch which ones just ran.",
            "Touch the vault, then run to an exit. The thieves win if half the crew gets out in 12 rounds.",
        ],
        "controls": "Guard: tap cameras. Thieves: tap an arrow to move, or stay still.",
    },
    "stock_panic": {
        "title": "Stock Panic",
        "objective": "Finish with the richest portfolio when the market closes.",
        "rules": [
            "Everyone starts with the same portfolio.",
            "Buy and sell on your phone as prices swing on the TV.",
            "Prices move every round -- panic selling locks in losses.",
            "The richest portfolio when the market closes wins.",
        ],
        "controls": "Swipe to buy and sell on your phone.",
    },
    "mind_meld": {
        "title": "Mind Meld",
        "objective": "Think of the same word as somebody else.",
        "rules": [
            "The TV shows a category. Everyone types one word that fits it.",
            "Match at least one other player and you both score 100.",
            "Small spelling differences still count as a match.",
            "The obvious answer usually beats the clever one.",
            "The most melds after five rounds wins.",
        ],
        "controls": "Type your word on your phone.",
    },
    "hot_grid": {
        "title": "Hot Grid",
        "objective": "Grab coins, dodge traps, and finish with the most points.",
        "rules": [
            "Take turns flipping tiles on the shared grid.",
            "Coins score points, traps burn points, teleports award bonus points.",
            "Revealed tiles stay revealed until the grid is cleared.",
            "The most points when the grid is cleared wins.",
        ],
        "controls": "Tap grid cells on your phone.",
    },
    "speed_sculptor": {
        "title": "Speed Sculptor",
        "objective": "Draw it fast, then win the room's vote.",
        "rules": [
            "Everyone gets the same thing to draw, and 25 seconds to draw it.",
            "All the drawings go up on the TV together.",
            "Vote for your favourite on your phone. You cannot vote for your own.",
            "Every vote you win is worth 50 points.",
            "The best artist after three rounds wins.",
        ],
        "controls": "Draw with your finger, then tap to vote.",
    },
    "pong": {
        "title": "Pong",
        "objective": "Outscore your opponent.",
        "rules": [
            "Move your paddle up and down to return the ball.",
            "First to the target score wins the match.",
            "Every bounce speeds the ball up -- watch the angle.",
        ],
        "controls": "Tilt your phone to move the paddle.",
    },
    "connect4": {
        "title": "Four in a Row",
        "objective": "Line up four of your discs before anyone else does.",
        "rules": [
            "Drop your discs into the grid on your turn.",
            "The first line of four, across, down or diagonal, wins.",
            "Block your rival's runs while building your own.",
            "More than two players? The winner stays on and the next player steps up.",
            "Predict each winner on your phone while you wait. A right call scores 50.",
        ],
        "controls": "Tap a column on your phone.",
    },
    "chess": {
        "title": "Chess",
        "objective": "Capture the opponent's king.",
        "rules": [
            "Simplified chess on the shared board -- no castling or en passant.",
            "Tap a piece, then tap its destination square.",
            "Capturing the king wins; pawns auto-promote to queen.",
            "If a side has no legal moves, the game is a draw.",
        ],
        "controls": "Tap pieces and squares on your phone.",
    },
    "snake_ladder": {
        "title": "Snake & Ladder",
        "objective": "Reach square 100 first.",
        "rules": [
            "Roll the die on your turn to move forward.",
            "Climb ladders to jump ahead; snakes slide you back down.",
            "Roll a 6 and you roll again, up to three times in a row.",
            "Not your turn? Bet on what the next roll will hit: a snake, a ladder or neither.",
            "You need the exact roll to land on 100. The first one there wins.",
        ],
        "controls": "Shake your phone or tap the die to roll.",
    },
    "roulette": {
        "title": "Roulette",
        "objective": "Beat the wheel and leave with the biggest stack.",
        "rules": [
            "Everyone starts with 1000 chips. Bet on numbers, colours or sections.",
            "The first chip down starts a 25 second clock. Tap done when you have finished betting.",
            "A single number pays 36 times your bet, a dozen pays 3, red or black pays 2.",
            "Lost it all? The house lends you 200 chips, twice at most.",
            "The biggest stack after the last spin wins: 15 spins, unless the host picks fewer or more.",
        ],
        "controls": "Tap to place chips on your phone.",
    },
    "raja_mantri": {
        "title": "Raja Mantri",
        "objective": "Sipahi: name the Chor. Chor: keep a straight face.",
        "rules": [
            "Each round deals four secret roles: Raja, Mantri, Sipahi and Chor.",
            "The Raja is shown on the TV. The other three keep quiet about who they are, or lie.",
            "The Sipahi has 45 seconds to question the table and accuse the Chor.",
            "Right, and the Sipahi scores 500. Wrong, and the Chor scores 500.",
            "The Raja always gets 1000 and the Mantri 800. Everyone is the Raja equally often, and the top score wins.",
        ],
        "controls": "The Sipahi taps a name to accuse.",
    },
    "memory": {
        "title": "Memory",
        "objective": "Collect the most matching pairs.",
        "rules": [
            "Tiles start face down on the TV.",
            "Flip two tiles on your turn; keep them if they match.",
            "Remember where cards are -- mismatches flip back over.",
            "The most pairs when the board is cleared wins.",
        ],
        "controls": "Tap tiles on your phone.",
    },
    "digit_guess": {
        "title": "Digit Guess",
        "objective": "Crack the secret code in the fewest guesses.",
        "rules": [
            "One player sets a secret multi-digit code.",
            "After each guess you learn how each digit compares.",
            "Use the hints to narrow the code down.",
            "The fewest guesses to crack it wins.",
        ],
        "controls": "Tap digits on your phone.",
    },
    # ---- Party ---------------------------------------------------------
    "bluff_it": {
        "title": "Bluff It",
        "objective": "Fool your friends with a fake answer, and spot the real one.",
        "rules": [
            "The TV asks a strange question. Everyone makes up an answer that sounds true.",
            "Your answers go up on the TV with the real one hidden among them.",
            "Pick the one you believe. Finding the truth scores 1000.",
            "Every player your answer fools gives you 500.",
            "In a small group the house adds a few fakes of its own.",
        ],
        "controls": "Type your bluff, then tap the answer you believe.",
    },
    "last_tap": {
        "title": "Last Tap Standing",
        "objective": "Be the last player with lives left.",
        "rules": [
            "Every round is a different quick challenge on your phone.",
            "Fastest finger: wait for GO, then tap. Tapping early is a false start.",
            "Keep tapping: the most taps wins. Find the colour: tap the tile the TV names.",
            "No greys: tap every colour, never a grey. Count up: tap 1, 2, 3 in order.",
            "The weakest player each round loses a life. No lives left, you are out.",
        ],
        "controls": "Tap, and watch the TV for what to do.",
    },
    "herd": {
        "title": "Herd",
        "objective": "Give the answer everyone else will give.",
        "rules": [
            "Answer each question with the first thing the room would say.",
            "The more people who gave your answer, the more you all score.",
            "The biggest herd gets a bonus. An answer nobody shares scores nothing.",
            "Small spelling differences still count as the same answer.",
            "The most points after six rounds wins.",
        ],
        "controls": "Type your answer on your phone.",
    },
    "emoji_movie": {
        "title": "Emoji Charades",
        "objective": "Describe and guess movie titles.",
        "rules": [
            "One player describes a movie title using only emoji.",
            "Everyone else guesses the title on their phone.",
            "Faster correct guesses score more for both sides.",
            "The best describers and guessers top the board.",
        ],
        "controls": "Type emoji and tap guesses on your phone.",
    },
    "npat": {
        "title": "Name Place Animal Thing",
        "objective": "Fill all four boxes before your friends do.",
        "rules": [
            "Each round draws a letter. Write a Name, Place, Animal and Thing that start with it.",
            "An answer nobody else wrote scores 10. A shared one scores 5.",
            "The first full sheet starts the count: everyone else has 15 seconds left.",
            "Whatever is on your phone when time runs out is sent for you.",
            "The most points after five rounds wins.",
        ],
        "controls": "Type your answers on your phone.",
    },
    "antakshari": {
        "title": "Antakshari",
        "objective": "Out-sing the other team: first to 16 points, or ahead after 15 minutes.",
        "rules": [
            "Two teams take turns. The TV shows the letter and a 30 second timer.",
            "The team on turn SINGS a song starting with that letter, out loud.",
            "The other team judges on their phones: Sang it scores 2 points, Missed does not.",
            "Stuck for 20 seconds? The singers can take a hint on their phones, and the song then scores 1.",
            "After Sang it, the singers tap the last letter of their song to set the next letter.",
            "A miss or the buzzer hands the same letter to the other team. Q, X and Z skip to a new letter.",
        ],
        "controls": "No typing: sing out loud, then tap Sang it, Missed or a letter on your phone.",
    },
    "most_likely_to": {
        "title": "Most Likely To",
        "objective": "Work out who the room will point at.",
        "rules": [
            "The TV asks who is most likely to do something.",
            "Everyone secretly votes for a player. You cannot vote for yourself.",
            "Each vote you get scores 100, and the most votes adds 250.",
            "Pick the same player as most of the room and you score 100 too.",
            "The votes show all at once. Defend yourself.",
        ],
        "controls": "Tap a player on your phone to vote.",
    },
    "host_lies": {
        "title": "Two Truths and a Lie",
        "objective": "Spot your friends' lies, and fool them with yours.",
        "rules": [
            "Everyone types three things about themselves on their phone: two true, one lie. Mark which is the lie.",
            "One by one, each player's three statements go up on the TV.",
            "Grill them out loud: ask questions, watch their face.",
            "Everyone else picks the lie on their phone. Spotting it scores 100.",
            "The player in the hot seat scores 50 for every friend they fooled.",
        ],
        "controls": "Type your three statements, then tap the one you think is the lie.",
    },
    "would_rather": {
        "title": "Would You Rather",
        "objective": "Pick a side, then talk the others round.",
        "rules": [
            "The TV shows two choices. Would you rather have A or B?",
            "Everyone secretly picks a side on their phone.",
            "The reveal shows how the room split, and who chose what.",
            "Going with the crowd scores 100. Standing alone on your side scores 150.",
            "The smaller side then defends its choice out loud. Convince the others for bonus points.",
        ],
        "controls": "Tap A or B on your phone.",
    },
    "never_have_i_ever": {
        "title": "Never Have I Ever",
        "objective": "Own up to the things you have done. The most confessions wins, tongue in cheek.",
        "rules": [
            "The host picks a pack first: a family-safe mix, themed packs, or an 18+ pack.",
            "The TV reads a statement: Never have I ever...",
            "Everyone secretly taps I have or Never on their phone.",
            "The reveal shows who has. One confessor is picked to tell the story.",
            "Each confession scores 1 point.",
        ],
        "controls": "Tap I have or Never on your phone.",
    },
    "guess_the_song": {
        "title": "Guess the Song",
        "objective": "Name a song that fits the word before the clock runs out.",
        "rules": [
            "A word shows on the TV and every phone, such as Baarish (rain).",
            "The team shouts a song with that word, its meaning, or the word in the scene.",
            "A judge from the other team sees example answers and taps Guessed or Not guessed.",
            "A guess scores 10 for the team, or 5 once the English hint is out.",
            "After 20 seconds the guessing team can ask for the hint on their own phones.",
            "A miss reveals the answers on the TV, with a joke.",
        ],
        "controls": "Shout your answers. The judge taps Guessed or Not guessed.",
    },
    "truth_or_dare": {
        "title": "Truth or Dare",
        "objective": "Tell the truth or take the dare. Lie and the punishment is worse.",
        "rules": [
            "The host adds everyone's name on their phone, picks a level and starts. Nobody else needs the app.",
            "The TV picks a player at random and asks: truth or dare?",
            "The TV reads the card out loud. Answer honestly, or perform the dare.",
            "You may switch once per turn, from truth to dare or back.",
            "If the room thinks you lied, the host taps Caught lying and you get a bigger punishment.",
            "Truth +1, dare +2, lying -1, skipping a card -1, skipping a punishment -2.",
        ],
        "controls": "Host phone: pick the player's choice, then tap Done, Skip or Caught lying.",
    },
    "brain_battle": {
        "title": "Brain Battle",
        "objective": "Out-think the room across twelve brain puzzles.",
        "rules": [
            "Each round the TV shows a puzzle: patterns, maths, memory, logic, words or shapes.",
            "Memory rounds flash digits on the TV first -- watch closely before they vanish.",
            "Lock in one of four answers on your phone; your first tap is final.",
            "Correct answers score 500 plus up to 500 more for speed.",
            "Puzzles get harder as the game goes on; the top brain wins a title.",
        ],
        "controls": "Tap A, B, C or D on your phone.",
    },
    # ---- Travel Mode (voice-first, one phone, car speakers) ------------
    "story_chain": {
        "title": "Story Chain",
        "objective": "Build the funniest story one sentence at a time.",
        "rules": [
            "Players take turns adding one spoken sentence to the story.",
            "The story so far is read aloud before every turn.",
            "Each player adds two sentences, then the story ends.",
            "Everyone votes for the funniest contributor; the top pick wins bonus points.",
        ],
        "controls": "Type each spoken sentence on the host phone; tap to vote.",
    },
    # ---- Talk games (argue and ask out loud) ---------------------------
    "hot_takes": {
        "title": "Hot Takes",
        "objective": "Win the room's vote by arguing your side out loud.",
        "rules": [
            "Each round two players debate a prompt on the TV: one FOR, one AGAINST.",
            "Your phone shows your side and a few argument starters if you need them.",
            "FOR argues first for 30 seconds, then switch: AGAINST gets 30 seconds.",
            "Everyone else votes on their phone for who argued better.",
            "The winner scores big, with a bonus for a landslide; everyone gets a turn to debate.",
        ],
        "controls": "Talk out loud; tap Done to end your turn early, tap a side to vote.",
    },
    "twenty_questions": {
        "title": "20 Questions",
        "objective": "Work out the secret thing by asking yes or no questions out loud.",
        "rules": [
            "Each round one player is the Answerer and sees the secret on their phone.",
            "The TV shows only the category. Ask yes or no questions out loud.",
            "The Answerer taps Yes, No or Sometimes; every tap uses one of 20 questions.",
            "Tap I know it! to type a guess. Right scores more with questions left; wrong costs points and a question.",
            "The Answerer earns a bonus if the room solves it between questions 10 and 20.",
            "Race mode (pick it in the lobby): nobody answers. Everyone types questions on their phone, an AI answers, and the first right guess wins.",
        ],
        "controls": "Ask out loud; the Answerer taps answers, everyone else taps I know it! to guess.",
    },
    # ---- Mid group -----------------------------------------------------
    "cipher_grid": {
        "title": "Cipher Grid",
        "objective": "Find all of your team's words first.",
        "rules": [
            "Two teams share one grid of 25 words on the TV.",
            "Only the two spymasters see which words belong to which team.",
            "The spymaster gives one word and a number. It cannot be a word on the board.",
            "Teammates tap up to that many words, plus one. A wrong word ends the turn.",
            "Hit the assassin and your team loses at once.",
        ],
        "controls": "Spymaster: type a clue. Everyone else: tap words.",
    },
    "odd_one_out": {
        "title": "Odd One Out",
        "objective": "Find the Spy, or be the Spy and stay hidden.",
        "rules": [
            "Everyone's phone shows the same secret place, except the Spy's.",
            "Ask each other questions out loud. Show that you know the place without naming it.",
            "Ready to accuse? The vote opens once more than half the table calls for it.",
            "Catch the Spy and everyone else scores 1.",
            "The Spy scores 2 for getting away, or for naming the place at any time.",
        ],
        "controls": "Talk out loud, then tap to call the vote and to vote.",
    },
    "altered_memory": {
        "title": "Altered Memory",
        "objective": "Work out whose memory was altered. It might be yours.",
        "rules": [
            "Your phone shows a shelf of coloured things for a few seconds. Remember it.",
            "One person's shelf had two details changed. Nobody is told who, not even them.",
            "Answer four questions, see who said what, and argue about it.",
            "Then vote for whose shelf was altered. You can vote for yourself.",
            "Remembering your own shelf scores 50 an answer. Spotting the altered player scores 200.",
            "If it was you and you voted for yourself, you score 300.",
        ],
        "controls": "Keep your phone to yourself while the shelf is up, then tap to answer and vote.",
    },
    "shared_kolam": {
        "title": "Shared Kolam",
        "objective": "Together, join every thread into one.",
        "rules": [
            "Each colour is its own thread. Join them all into one thread and the board is done.",
            "A lettered knot shows the colours beside it. Two colours: tapping it can join them.",
            "One colour: tapping it can split that thread. A letter that shows twice moves in both places.",
            "Each phone can tap only its own letters, so talk before you tap.",
            "You share a few taps. Run out and the board starts again, and you lose 10 seconds.",
            "Every board is a harder level. Finish more than half and the whole room wins.",
        ],
        "controls": "Tap one of your letters.",
    },
    "knot_alone": {
        "title": "Knot Alone",
        "objective": "Move your ropes until no two of them cross.",
        "rules": [
            "Your ropes have your colour. Drag one of their ends to an empty hole.",
            "A rope can't move while another lies on it. Ask whoever is on top to go first.",
            "A rope you move lands on top, so look at who you are about to bury.",
            "A rope lights up when nothing crosses it. Light them all and the knot is free.",
            "Stuck? Ask to start the knot again or to skip it. More than half of you have to agree.",
            "All together: free more than half the knots. Race: the first team to free the same knot takes the round.",
        ],
        "controls": "Drag the end of a rope, or tap it and then tap a hole.",
    },
    "sealed_auction": {
        "title": "Sealed Auction",
        "objective": "Finish with the most valuable collection.",
        "rules": [
            "A new lot goes up each round. Everyone bids in secret.",
            "The highest bid wins the lot and pays for it.",
            "A tie at the top? Nobody gets it, and nobody pays.",
            "Every third lot is a power lot: extra coins, a steal, or double points on your next win.",
            "Coins left over at the end score nothing, so spend them well.",
        ],
        "controls": "Set your bid on your phone.",
    },
    "wavelength": {
        "title": "Spectrum",
        "objective": "Read the psychic's mind.",
        "rules": [
            "The psychic sees a hidden spot between two opposites, such as hot and cold.",
            "They type one clue that sits right at that spot.",
            "Everyone else talks it over and sets the dial together.",
            "Then each guesser calls it: is the real spot to the left or the right of the dial?",
            "The closer the dial, the more the whole team scores. A right call adds 100 for you.",
        ],
        "controls": "Psychic: type a clue. Everyone else: slide the dial, then call left or right.",
    },
    "kbc": {
        "title": "KBC Hot Seat",
        "objective": "Climb the prize ladder to the top.",
        "rules": [
            "One player takes the hot seat; the rest form the audience.",
            "Answer questions up a rising prize ladder.",
            "Lifelines: 50:50, Phone-a-Friend, and Audience Poll -- the poll asks the actual room.",
            "Walk away with your winnings or risk it all on the next question.",
        ],
        "controls": "Tap your answer on your phone.",
    },
    "bollywood_charades": {
        "title": "Dumb Charades",
        "objective": "Act it out, guess it fast.",
        "rules": [
            "One player sees a title on their phone and acts it out. No talking.",
            "Do not know it? The actor can swap the title twice.",
            "Everyone else types guesses. Spelling does not have to be perfect.",
            "Fast guesses score up to 500, and the actor gets 100 for each one.",
            "Everyone gets a turn to act.",
        ],
        "controls": "Actor: stand up and act. Everyone else: type guesses.",
    },
    # ---- Duel and co-op ------------------------------------------------
    "defuse": {
        "title": "Defuse",
        "objective": "Clear every module before the timer hits zero.",
        "rules": [
            "The bomb is on the TV. One player holds the pliers; everyone else has the manual.",
            "Read the rules out loud, listen, and tell the defuser what to do.",
            "Solve a module and the pliers pass to the next player.",
            "The rules change every time, so nobody can learn them by heart.",
            "Three mistakes and it blows, or two on Hard. You win or lose together.",
        ],
        "controls": "Defuser: cut, press or hold. Everyone else: read the manual out loud.",
    },
    "battleship": {
        "title": "Sea Battle",
        "objective": "Sink the entire enemy fleet first.",
        "rules": [
            "Your fleet is placed for you and shows only on your phone.",
            "Take turns firing at the other player's sea.",
            "Hit a ship and you fire again.",
            "Sink every ship to win.",
            "More than two players? It is a knockout on a smaller sea. Predict the winner while you wait.",
        ],
        "controls": "Tap a square on your phone to fire.",
    },
    "air_hockey": {
        "title": "Air Hockey",
        "objective": "Outscore your opponent.",
        "rules": [
            "A real-time puck match plays out on the TV.",
            "Move your paddle to block shots and strike back.",
            "First to the target score wins.",
        ],
        "controls": "Tilt your phone to move the paddle.",
    },
    "heist_escape": {
        "title": "Heist Escape",
        "objective": "Escape the vault together before time runs out.",
        "rules": [
            "You all move one runner through a maze with invisible walls.",
            "Each phone shows some of the walls. Nobody can see all of them.",
            "Describe your walls out loud and agree on the way.",
            "Bumping into a wall costs 10 seconds: 5 on Easy, 15 on Hard.",
            "Reach the exit in time and everybody wins.",
        ],
        "controls": "Tap an arrow to move the runner.",
    },
    "ludo": {
        "title": "Ludo",
        "objective": "Bring your tokens home first.",
        "rules": [
            "Roll the dice on your turn to move.",
            "A six gets a token out of base and earns another roll.",
            "Land on an opponent to send their token back home.",
            "Start squares and star squares are safe: tokens there can never be captured.",
            "First to bring all four tokens home wins, or the first two or one if the host wants a short race.",
        ],
        "controls": "Shake to roll, tap a token to move.",
    },
    "carrom": {
        "title": "Carrom",
        "objective": "Pocket all of your coins first.",
        "rules": [
            "Flick the striker to pocket your coins.",
            "Aim and power come from a drag on your phone.",
            "Pocket the queen, then cover it with another coin.",
            "Clear all your coins first to win.",
        ],
        "controls": "Drag on your phone to aim and flick.",
    },
    "teen_patti": {
        "title": "Teen Patti",
        "objective": "Finish with the most chips after five hands.",
        "rules": [
            "Three cards each, secret on your phone. Every hand starts with a small boot in the pot.",
            "Play blind, without looking, and you pay half. See your cards and you pay full.",
            "Call to stay in, raise to push, or pack to give up the hand.",
            "With two players left, either one can ask for a show. The best three cards win.",
            "The boot grows, so the last hands decide it.",
        ],
        "controls": "Tap to see, call, raise, pack or show.",
    },
    # ---- Solo ----------------------------------------------------------
    "neon_snake": {
        "title": "Neon Snake",
        "objective": "Grow the longest snake without crashing.",
        "rules": [
            "Steer the snake around the arena.",
            "Eat pellets to grow longer.",
            "Avoid the walls and your own tail.",
            "The snake gets faster the longer you survive.",
        ],
        "controls": "Steer with the Siri Remote D-pad.",
    },
    "twenty48": {
        "title": "2048",
        "objective": "Reach the 2048 tile.",
        "rules": [
            "Slide the tiles; matching numbers merge into one.",
            "Every move spawns a new tile on the board.",
            "The board fills up fast -- plan ahead.",
            "Reach 2048 to win; a full board with no moves ends the run.",
        ],
        "controls": "Swipe on the Siri Remote touch surface.",
    },
    "brick_breaker": {
        "title": "Brick Breaker",
        "objective": "Clear every brick.",
        "rules": [
            "Bounce the ball with your paddle to smash bricks.",
            "Slide to move the paddle -- do not drop the ball.",
            "Some bricks take more than one hit.",
            "Clear all the bricks to advance.",
        ],
        "controls": "Slide on the Siri Remote, or tilt your phone.",
    },
    "simon_says": {
        "title": "Simon Says",
        "objective": "Repeat the longest sequence.",
        "rules": [
            "Watch the four-color sequence light up.",
            "Repeat it back exactly, in order.",
            "The sequence grows by one each round.",
            "One wrong press ends the run.",
        ],
        "controls": "Press with the Siri Remote D-pad.",
    },
    "atlas": {
        "title": "Atlas",
        "objective": "Keep the place-name chain alive and be the last player standing.",
        "rules": [
            "On your turn, SAY a place out loud that starts with the letter on the TV.",
            "Everyone else taps Valid or Out! on their phone; a majority decides.",
            "Tap Next once you have said it, then tap the last letter of your place.",
            "An Out! majority or running out of time costs a life. Three lives each.",
            "The clock gets shorter every lap. Q, X and Z skip to a new letter.",
        ],
        "controls": "No typing: talk out loud, then tap Next, Valid, Out! or a letter on your phone.",
    },
    # ---- Co-op arcade --------------------------------------------------
    "blast_runners": {
        "title": "Blast Runners",
        "objective": "Clear all 25 levels together as a team.",
        "rules": [
            "A 25-level co-op dungeon crawl plays out on the TV.",
            "The whole team shares one life pool -- protect it.",
            "Steer your runner and blast the enemies.",
            "If the shared lives run out, the run ends for everyone.",
        ],
        "controls": "Steer with the D-pad, press the action button to blast.",
    },
}

_FALLBACK = {
    "title": "Game",
    "objective": "Have fun and outscore everyone.",
    "rules": [
        "The rules for this game are on their way.",
        "Follow the prompts on the TV.",
        "Ask the host if anything is unclear.",
    ],
    "controls": "Follow the prompts on the TV.",
}


def rules_for(game_id: str) -> dict:
    """Return the ``game_started`` rules payload for ``game_id``.

    Unknown ids (anything falling back to ``PlaceholderEngine``) get a
    generic entry so the payload shape is never missing.
    """
    entry = RULES.get(game_id, _FALLBACK)
    return {
        "gameID": game_id,
        "title": entry["title"],
        "objective": entry["objective"],
        "rules": list(entry["rules"]),
        "controls": entry["controls"],
    }
