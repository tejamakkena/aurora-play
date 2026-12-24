from flask import Blueprint, request, jsonify, render_template, session

trivia_bp = Blueprint('trivia', __name__)


def quiz_settings(topic, difficulty, count):
    """What the page asked for, cut to sane sizes: it goes into a paid prompt.

    The same caps as the newer quiz addresses. Used by the web address and by
    the multiplayer room, which used to pass its own through unchecked.
    """
    topic = " ".join(str(topic or '').split())[:80] or 'general knowledge'
    difficulty = str(difficulty or '').lower()
    if difficulty not in ('easy', 'medium', 'hard'):
        difficulty = 'medium'
    try:
        count = max(1, min(int(count), 20))
    except (TypeError, ValueError, OverflowError):
        count = 5
    return topic, difficulty, count


def _clean_question(item):
    """One model answer as the page expects it, or None when it is malformed."""
    if not isinstance(item, dict):
        return None
    options, answer = item.get('options'), item.get('correct_answer')
    if (not item.get('question') or not isinstance(options, list) or len(options) != 4
            or not isinstance(answer, int) or not 0 <= answer <= 3):
        return None
    return {
        'question': str(item['question'])[:300],
        'options': [str(o)[:160] for o in options],
        'correct_answer': answer,
        'explanation': str(item.get('explanation') or '')[:300],
    }


def generate_questions_sync(topic, difficulty, count):
    """Synchronous function to generate questions (for Socket.IO)"""
    prompt = f"""Generate {count} multiple-choice trivia questions about {topic} with {difficulty} difficulty level.

For each question, provide:
1. The question text
2. Four answer options (labeled A, B, C, D)
3. The correct answer index (0-3)
4. A brief explanation (optional)

Return the response as a JSON array with this exact structure:
[
  {{"question": "Question text here?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": 0,
    "explanation": "Brief explanation"
  }}
]

Make sure the questions are:
- Factually accurate
- Clear and unambiguous
- Appropriately difficult for {difficulty} level
- Diverse and interesting
- Have only one correct answer

Return ONLY the JSON array, no additional text."""

    from games import llm_json
    items, _provider = llm_json.json_items(
        prompt + '\nIf you must return an object, use {"items": [...]}.')
    questions = [q for q in (_clean_question(i) for i in items) if q][:count]
    if not questions:
        raise llm_json.LLMError("no usable questions")
    return questions


@trivia_bp.route('/')
def index():
    return render_template('games/trivia.html')


@trivia_bp.route('/generate', methods=['POST'])
def generate_questions():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    topic, difficulty, count = quiz_settings(
        data.get('topic'), data.get('difficulty'), data.get('count'))

    try:
        questions = generate_questions_sync(topic, difficulty, count)

        return jsonify({
            'success': True,
            'questions': questions
        })

    except Exception as e:
        print(f"Error generating questions: {e}")
        return jsonify({
            'success': False,
            'error': 'Failed to generate trivia questions. Please try again.'
        }), 502
