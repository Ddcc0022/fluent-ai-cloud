"""Original CC0 reading-comprehension data shared by the API tests and seed tooling."""
SOURCE_NAME = "Fluent AI original comprehension questions"
SOURCE_URL = "https://github.com/Ddcc0022/fluent-ai-cloud"
LICENSE = "CC0-1.0"
LICENSE_TIER = "commercial_safe"
USAGE_POLICY = "Original authored; commercial use allowed; no external source text"

# A grounded, deterministic demo quiz for the historical A2 lesson. These IDs
# are inserted only if that lesson exists in the database; no phantom questions
# are created on an empty or unrelated reading catalog.
DEMO_ID = "e523e362-6ad5-4789-9980-afaab0e29637"
QUESTIONS = (
    ("demo-question-quiet-morning-01", "When does the speaker open the window?", ("Before breakfast.", "Before dinner.", "At the end of the day."), 0),
    ("demo-question-quiet-morning-02", "How does the passage describe the morning air?", ("It is cool.", "It is warm and wet.", "It is too hot to breathe."), 0),
    ("demo-question-quiet-morning-03", "What is the street like in the morning?", ("It is quiet.", "It is full of traffic.", "It is closed for repairs."), 0),
)

# One authored question for each of the original A1–B2 readings in batch b2.
# Their lesson UUIDs come from that seed map, so answer evidence stays attached
# to the original passage rather than to a title or date.
# UUIDs and question IDs are checked against the original seed map before
# deployment; each row points back to its matching reading lesson.
ORIGINAL_QUESTIONS = (
    ("d52645c8-a164-5f20-958b-876086953922", "fa-question-b2-r001", "What does Nora plant on Sunday?", ("Three seeds", "A red flower", "A green leaf"), 0),
    ("d4ffd4f1-9bf3-57b1-b4d3-4dd56e12634c", "fa-question-b2-r002", "What does Tom hold while he walks with Lily?", ("The umbrella", "The books", "A chair"), 0),
    ("05d14b1a-4c6b-5eb5-b26b-fbaa12aa2ee6", "fa-question-b2-r003", "What does Ali bring to the cat?", ("Water", "A book", "Mail"), 0),
    ("bbeb2458-6e65-5fbc-a871-43639e15ebe5", "fa-question-b2-r004", "What does Mr. Chen give Mrs. Park?", ("Apples", "Money", "Bread"), 0),
    ("272d370b-364a-56ef-93c8-10aec8169cfb", "fa-question-b2-r005", "What does Sam's team do after they fall?", ("Stand up again", "Leave the park", "Take a tree home"), 0),
    ("2f2d3b09-b785-5754-8ba9-c2daf176a239", "fa-question-b2-r006", "Where was the library book?", ("At the library desk", "Under the bed", "Behind the sofa"), 0),
    ("eef6003f-83aa-5016-9cab-dc1e49e27214", "fa-question-b2-r007", "What does Maya tie to sticks?", ("Tomato stems", "Her diary", "A wooden fence"), 0),
    ("7897f500-dde8-52af-a069-951ad291b91f", "fa-question-b2-r008", "What does Mr. Liu find inside the music box?", ("A tiny broken wheel", "A clock", "A music book"), 0),
    ("22734311-eae9-59c4-b825-e69b4aaf9115", "fa-question-b2-r009", "Why is Mr. Liu unhappy about the new bus route?", ("It no longer stops near the market", "It costs more", "It takes him to a clinic"), 0),
    ("12f64252-27fc-5e85-bbb6-46caec119701", "fa-question-b2-r010", "When does the new neighbor practise the piano?", ("After dinner", "Before breakfast", "At lunchtime"), 0),
    ("c238a5a9-a8c5-50e6-94ba-6c51e4bfaaa1", "fa-question-b2-r011", "What is really taking the turnips?", ("A rabbit", "A neighbor", "A strong wind"), 0),
    ("6beb0340-e69c-5ac2-a942-e51493d9f234", "fa-question-b2-r012", "What does the student paint at the far end of the map?", ("A red house", "A mountain", "A blue river"), 0),
    ("d9eb87be-aa03-57d6-8321-66c39842d85b", "fa-question-b2-r013", "Why did the final bridge hold the stones?", ("The folded center spread the weight", "The tape was stronger", "The stones were lighter"), 0),
    ("c5b89f16-9b0d-5455-923f-c84f77c4ee50", "fa-question-b2-r014", "What did the neighbor bring the next day?", ("A jar of jam", "More sugar", "A library book"), 0),
    ("9987798b-484d-5513-86e0-1aa370f61ba6", "fa-question-b2-r015", "Why did the traveler spend an hour in the market town?", ("The last connection had left", "His friend asked him to stop", "He wanted to buy a train"), 0),
    ("450347fe-08d6-56f6-bbeb-2e8a08cf5d78", "fa-question-b2-r016", "What do the students find in the basement?", ("A strong spade", "Vegetable seeds", "Flower beds"), 0),
    ("314844e4-3cf8-5bc0-b8ad-c2ee3f13fcd6", "fa-question-b2-r017", "How did the quiet morning help an older woman?", ("She studied for an exam", "She met friends by the shelves", "She learned to read"), 0),
    ("a5eb1d05-836d-5ab2-8d89-05d8dfacf70c", "fa-question-b2-r018", "What does Mr. Lu do when traffic blocks the road?", ("He checks that everyone is comfortable", "He asks for payment", "He returns home alone"), 0),
    ("8b3cb740-9dc8-55f5-9219-4a88d70bf069", "fa-question-b2-r019", "What did the rubber ring help fix?", ("A leaking bucket", "A bicycle cup clip", "A rain lid"), 0),
    ("8a63bcf1-6066-5b7d-8166-b09822c4ffaf", "fa-question-b2-r020", "What does the walk leader tell beginners to do first?", ("Use their eyes", "Check their phones", "Count the chairs"), 0),
    ("f98dcf70-cd3e-5f55-8cbc-401c505cadad", "fa-question-b2-r021", "What should you do for a two-minute task?", ("Do it immediately", "Write a reminder", "Wait until it is important"), 0),
    ("46b237f9-9de3-5148-9fc0-9beaf5580df1", "fa-question-b2-r022", "What joins the pieces of glass?", ("A thin metal strip", "Colored paper", "A wooden frame"), 0),
    ("5ee16bce-b211-508f-9eac-4629fffdae71", "fa-question-b2-r023", "Where did the family find the key that fit?", ("In a box of old spoons", "Under the rain", "In a recipe book"), 0),
    ("41e4ea66-205c-5d3e-b84b-a4c4397b91f5", "fa-question-b2-r024", "Why can walking beat driving in the old city?", ("A pedestrian can use a narrow arch", "The shops open late", "Every street follows a grid"), 0),
)

# Each answer above (index 0) is checked against the passage directly. The
# stable choice IDs below are shared by both database readers; the public API
# emits only id, prompt, choices and answer.
def original_question_lookup() -> dict[str, tuple[str, str, tuple[str, str, str]]]:
    return {lesson_id: (identifier, prompt, choices) for lesson_id, identifier, prompt, choices, _ in ORIGINAL_QUESTIONS}
