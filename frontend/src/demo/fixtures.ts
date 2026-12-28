import type { Audit, Conversation, Lead, Message, Review, Rule } from '../api'
import image from '../../../examples/demo_media/python-course-post.jpg?url'
import reel from '../../../examples/demo_media/python-course-reel.mp4?url'
import story from '../../../examples/demo_media/python-course-story.jpg?url'

export const iso = (hours = 0) => new Date(Date.now() + hours * 3600000).toISOString()
export const campaignBrief = {
  business: 'Harbor Code School', objective: 'Introduce Python to first-time coders',
  audience: 'Curious beginners', description: 'A fictional Python workshop', facts: 'Practice with a sample dataset',
  tone: 'Friendly', duration: 7, formats: ['image', 'reel', 'story'],
}
export type Brief = typeof campaignBrief
export function makePlan(brief: Brief) {
  const concepts = ['Introduce the workshop', 'Show a small dataset exercise', 'Answer a beginner question']
  return {
    name: brief.business + ' outreach', objective: brief.objective,
    ideas: brief.formats.map((format, index) => ({
      format, day: Math.min(index + 1, brief.duration), concept: concepts[index % concepts.length],
      caption: `${brief.business}: ${concepts[index % concepts.length]}. ${brief.description}`,
    })),
    hashtags: ['#LearnPython', '#BeginnerCoding'], keywords: ['PYTHON'],
    questions: ['What would you like to build?', 'Have you tried Python before?'],
    public_reply: 'Thanks for your interest in the workshop!', private_reply: 'What would you like to learn first?',
  }
}
export type Campaign = {
  id: number; brief: Brief; plan: ReturnType<typeof makePlan>; revision: number; state: 'draft' | 'reviewed' | 'active'
}
export const media = {
  image: { mime: 'image/jpeg', source: image },
  reel: { mime: 'video/mp4', source: reel },
  story: { mime: 'image/jpeg', source: story },
}
export type Kind = keyof typeof media
export type Profile = {
  id: number; active: boolean; name: string; description: string; hours: string; contact: string;
  tone: string; instructions: string; faqs: string
}
export type Job = {
  id: number; kind: Kind; mime: string; source: string; caption: string; state: string;
  scheduled_at: string | null; approved_at: string | null; created_at: string;
  outcome: string | null; requests: number; http_status: null; meta_code: null; revision: number
}
export function makeJob(id: number, kind: Kind, caption: string): Job {
  return {
    id, kind, ...media[kind], caption, state: 'draft', scheduled_at: null, approved_at: null,
    created_at: iso(), outcome: null, requests: 0, http_status: null, meta_code: null, revision: 0,
  }
}
export function seed() {
  const leads: Lead[] = [
    { conversation_id: 1, name: 'Maya Fern', email: 'maya@example.com', phone: null, interest: 'Python workshop', experience: 'Beginner', requirements: 'Analyze a small dataset', status: 'new', updated_at: iso(-1), score: 85, band: 'hot', factors: { intent: 35, product: 20, engagement: 10, contact: 10, consent: 10 } },
    { conversation_id: 2, name: 'Theo Linden', email: null, phone: null, interest: 'Data visualization', experience: 'Beginner', requirements: null, status: 'new', updated_at: iso(-4), score: 45, band: 'warm', factors: { product: 20, engagement: 15, consent: 10 } },
  ]
  const conversations: Conversation[] = leads.map(lead => ({
    id: lead.conversation_id, status: 'open', last_inbound_at: lead.updated_at, automation_paused: false,
    human_takeover: false, lead_id: lead.conversation_id, lead_name: lead.name,
  }))
  const messages: Record<number, Message[]> = {
    1: [
      { event_id: 1, direction: 'inbound', text: 'I’m new to Python. What could I build with a small dataset?', recorded_at: iso(-1), status: 'received', http_status: null, source: 'customer' },
      { event_id: 1, direction: 'outbound', text: 'Try charting a week of temperatures. Start by calculating the daily average, then plot the results. What kind of data interests you?', recorded_at: iso(-0.9), status: 'draft', http_status: null, source: 'ai' },
    ],
    2: [{ event_id: 2, direction: 'inbound', text: 'Do I need coding experience to try data visualization?', recorded_at: iso(-4), status: 'received', http_status: null, source: 'customer' }],
  }
  const campaigns: Campaign[] = [{ id: 1, brief: campaignBrief, plan: makePlan(campaignBrief), revision: 1, state: 'active' }]
  const profiles: Profile[] = [{
    id: 1, name: 'Harbor Code School', active: true, description: 'Fictional beginner Python workshop',
    hours: '', contact: '', tone: 'Friendly', instructions: 'Use the supplied workshop notes.', faqs: 'No prior programming experience is required.',
  }]
  const rules: Rule[] = [{ id: 1, name: 'Python workshop', keywords: ['PYTHON'], media_id: null, public_reply: 'Thanks for your interest!', private_reply: 'What would you like to build?', enabled: false }]
  const audit: Audit[] = []
  const reviews: Record<number, Review[]> = {}
  return {
    leads, conversations, messages, campaigns, profiles, rules, audit, reviews,
    jobs: [makeJob(1, 'image', 'Take your first steps with Python.'), makeJob(2, 'reel', 'Try a small project.'), makeJob(3, 'story', '')],
    documents: [
      { id: 1, filename: 'fictional-workshop.md', indexed_at: iso(-24), chunks: 1, embedded: 0, profileId: 1,
        body: 'The beginner Python workshop covers variables, loops and functions. No prior programming experience is required.' },
      { id: 2, filename: 'fictional-projects.md', indexed_at: iso(-24), chunks: 1, embedded: 0, profileId: 1,
        body: 'For a first data project, load a small weather dataset with Pandas. Calculate average temperatures and plot a line chart.' },
    ],
    attributed: new Map<number, { events: Set<number>; conversations: Set<number> }>(),
  }
}
