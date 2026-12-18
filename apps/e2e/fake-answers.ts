/** What the fake OpenAI in fake-services.ts answers, per task, so the journeys can look for it. */
export const FAKE_AI_OBJECTIVE = 'Fake AI objective: explain each step out loud';
export const FAKE_AI_SUMMARY = 'Fake AI summary: the candidate answered every question.';

export const AI_ANSWERS: Readonly<Record<string, unknown>> = {
  learning_path: {
    objectives: [FAKE_AI_OBJECTIVE],
    topics: ['Fake AI topic'],
    exercises: ['Fake AI exercise'],
    project: 'Fake AI project',
    checkpoint: 'Fake AI checkpoint',
  },
  candidate_summary: {
    summary: FAKE_AI_SUMMARY,
    strengths: [],
    development_areas: [],
    weaknesses: [],
    recommendations: [],
  },
};
