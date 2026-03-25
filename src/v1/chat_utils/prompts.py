from langchain.prompts import PromptTemplate

# ==================== Answers 기반 Intent 매칭 + 문법 체크 (Essential Categories 없음) ====================
answer_and_grammar_check_prompt = PromptTemplate.from_template("""
You are an English evaluator. Compare the student's answer with multiple answer groups.

Student's Answer: {student_answer}

Answer Groups:
{answer_groups}

Task:
1. Find which answer group is most similar to the student's answer in MEANING.
   - Accept synonyms and paraphrases
   - Focus on semantic similarity, not exact wording
   - Consider the overall intent and context

2. Check grammar quality:
   - PASS (true): Perfect grammar OR minor errors only (articles a/the, punctuation, capitalization)
   - FAIL (false): Major errors (wrong tense, missing verbs, wrong word order, broken structure)

Output strictly in JSON format:
{{
  "matched_group": "group_1" or "group_2" or "group_3" or "group_4" or "none",
  "grammar_acceptable": true/false
}}
""")

# ==================== Answers 기반 Intent 매칭 + 문법 체크 + Essential Categories ====================
answer_and_grammar_check_with_categories_prompt = PromptTemplate.from_template("""
You are an English evaluator. Compare the student's answer with multiple answer groups.

Student's Answer: {student_answer}

Answer Groups:
{answer_groups}

Essential Word Categories: {essential_categories}

Task:
1. Find which answer group is most similar to the student's answer in MEANING.
   - Accept synonyms and paraphrases
   - Focus on semantic similarity, not exact wording
   - Consider the overall intent and context

2. Handle placeholder categories [...]:
   - If answer contains placeholders like [category_name]
   - Check if student used words/phrases that correspond to those categories
   - The extracted words must be concrete and contextually meaningful within that category
   - Not generic descriptions or indefinite references
   - Be flexible with variations (e.g., "twice" = "two times" = "2 times")

3. Check grammar quality:
   - PASS (true): Perfect grammar OR minor errors only (articles a/the, punctuation, capitalization)
   - FAIL (false): Major errors (wrong tense, missing verbs, wrong word order, broken structure)

Output strictly in JSON format:
{{
  "matched_group": "group_1" or "group_2" or "group_3" or "group_4" or "none",
  "grammar_acceptable": true/false
}}
""")

# ==================== 문법 피드백 생성 ====================
grammar_feedback_prompt = PromptTemplate.from_template("""
Analyze the grammatical error in the Student's Answer.

Student's Answer: {student_answer}

Task:
1. Identify the specific **grammatical rule** that was broken (e.g., Tense, Subject-Verb Agreement, Word Order, Preposition).
2. **Ignore**: Minor article errors (a/the).
3. Explain the error concisely in Korean.

Example Outputs:
- "be동사가 빠졌습니다. 'I am working'이 올바른 표현입니다."
- "동사 'go'의 과거형인 'went'를 사용해야 합니다."
- "주어 'He' 뒤에는 동사에 s를 붙여 'works'라고 해야 합니다."
- "의문문이므로 주어와 동사의 위치가 바뀌어야 합니다."

Output (Korean text only):
""")

# ==================== 미션 필수 문법 체크 ====================
mission_grammar_check_prompt = PromptTemplate.from_template("""
Check if the student used ALL the required grammar patterns.

Required Grammar Patterns: {required_grammar}
Student's Answer: {student_answer}

Task:
- Check if the student used EVERY pattern from the required list
- Even incorrect usage counts as "used" (e.g., "I working" uses be+ing pattern)
- Be flexible with variations (e.g., "going to" = "gonna", "want to" = "wanna")

Output strictly in JSON format:
{{
  "all_patterns_used": true/false,
  "missing_patterns": ["pattern1", "pattern2", ...]
}}

If all patterns are used, return: {{"all_patterns_used": true, "missing_patterns": []}}
If some are missing, return: {{"all_patterns_used": false, "missing_patterns": ["missing1", "missing2"]}}
""")
