import React, { useEffect, useState } from 'react';
import { ArrowRight, Bot, Send, Sparkles } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import type { AIInsightCard, NavPage } from '@/types';
import { AlertBanner, Badge, Button, Card, INPUT_CLASS, statusVariant } from '@/components/UI';

const SAMPLE_QUESTIONS = [
  'Which medicines are likely to run out this week?',
  'Which facilities currently have surplus medicines?',
  'Which medicines have the highest expiry risk?',
  'How can we reduce Medicine X shortages?',
  'What should Facility A procure this month?',
  'Explain this redistribution recommendation.',
];

interface ChatEntry {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  engine?: string;
}

export function AIInsights({ onNavigate }: { onNavigate: (page: NavPage) => void }) {
  const [insights, setInsights] = useState<AIInsightCard[]>([]);
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Ask me about shortages, FEFO expiry risks, surplus redistribution, or procurement plans. Every answer is computed directly from MediBridge AI live analytics.',
      engine: 'Deterministic Explainable Analytics Engine',
    },
  ]);

  useEffect(() => {
    apiRequest<{ insights: AIInsightCard[] }>('/api/insights').then((res) =>
      setInsights(res.insights)
    );
  }, []);

  async function askQuestion(qText: string) {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: trimmed },
    ]);
    setQuestion('');
    setAsking(true);
    try {
      const res = await apiRequest<{ answer: string; engine: string }>(
        '/api/insights/ask',
        {
          method: 'POST',
          body: JSON.stringify({ question: trimmed }),
        }
      );
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res.answer,
          engine: res.engine,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          text: err instanceof Error ? err.message : 'Unable to answer right now.',
        },
      ]);
    } finally {
      setAsking(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    askQuestion(question);
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
      {/* Structured Explainable AI Decision Cards */}
      <div className="xl:col-span-7 space-y-4">
        <AlertBanner
          type="info"
          title="Transparent Decision Intelligence"
          message="Every AI insight below includes what was detected, root cause, supporting numerical evidence, expected impact, and explicit model assumptions. No numbers are fabricated."
        />

        {insights.map((ins) => (
          <Card key={ins.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[var(--color-teal)] shrink-0" />
                <h2 className="text-sm font-bold text-[var(--color-text)]">{ins.title}</h2>
              </div>
              <div className="flex items-center gap-1.5">
                <Badge variant="navy">{ins.category}</Badge>
                <Badge variant={statusVariant(ins.severity)}>{ins.severity}</Badge>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-[var(--color-surface-subtle)] p-3 border border-[var(--color-border)]">
                <p className="font-semibold text-[var(--color-text)]">What was detected</p>
                <p className="mt-1 text-[var(--color-text-muted)] leading-relaxed">
                  {ins.what_detected}
                </p>
              </div>
              <div className="rounded-lg bg-[var(--color-surface-subtle)] p-3 border border-[var(--color-border)]">
                <p className="font-semibold text-[var(--color-text)]">Why it happened</p>
                <p className="mt-1 text-[var(--color-text-muted)] leading-relaxed">
                  {ins.why_happened}
                </p>
              </div>
            </div>

            <div className="text-xs space-y-1.5">
              <p>
                <strong>Affected Facilities:</strong> {ins.affected_facilities.join(', ')}
              </p>
              <p>
                <strong>Supporting Evidence:</strong>{' '}
                <span className="text-[var(--color-text-muted)]">{ins.evidence}</span>
              </p>
              <p>
                <strong>Recommended Action:</strong>{' '}
                <span className="text-[var(--color-teal)] font-medium">
                  {ins.recommended_action}
                </span>
              </p>
              <p>
                <strong>Expected Impact:</strong>{' '}
                <span className="text-[var(--color-text-muted)]">{ins.expected_impact}</span>
              </p>
              <p className="text-[11px] text-[var(--color-text-muted)] italic">
                <strong>Assumptions &amp; Limitations:</strong> {ins.assumptions_and_limitations}
              </p>
            </div>

            <div className="flex justify-end border-t border-[var(--color-border)] pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => onNavigate(ins.linked_module)}
              >
                Open {ins.linked_module}
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </Card>
        ))}
      </div>

      {/* Interactive Grounded AI Supply Assistant */}
      <aside className="xl:col-span-5 xl:sticky xl:top-20">
        <Card className="flex flex-col h-[640px]">
          <div className="border-b border-[var(--color-border)] pb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="h-8 w-8 rounded-lg bg-[var(--color-navy)] text-white flex items-center justify-center">
                <Bot className="h-4 w-4 text-teal-300" />
              </div>
              <div>
                <h2 className="text-sm font-semibold">MediBridge AI Supply Assistant</h2>
                <p className="text-[11px] text-[var(--color-text-muted)]">
                  Grounded in real-time SQLite analytics
                </p>
              </div>
            </div>
            <Badge variant="teal">Read-Only Grounded</Badge>
          </div>

          <div className="flex flex-wrap gap-1.5 py-2.5 border-b border-[var(--color-border)]">
            {SAMPLE_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => askQuestion(q)}
                className="rounded-md border border-[var(--color-border)] bg-[var(--color-surface-subtle)] px-2 py-1 text-[11px] text-[var(--color-text-muted)] hover:border-[var(--color-teal)] hover:text-[var(--color-text)] text-left"
              >
                {q}
              </button>
            ))}
          </div>

          <div
            className="flex-1 overflow-y-auto py-3 space-y-3 pr-1"
            role="log"
            aria-live="polite"
            aria-label="AI Assistant Conversation"
          >
            {messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3 text-xs leading-relaxed ${
                  m.role === 'user'
                    ? 'ml-8 bg-[var(--color-navy)] text-white'
                    : 'mr-4 border border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text)]'
                }`}
              >
                <div className="whitespace-pre-wrap">{m.text}</div>
                {m.engine && (
                  <p className="mt-2 text-[10px] text-[var(--color-text-muted)]">
                    Source: {m.engine}
                  </p>
                )}
              </div>
            ))}
            {asking && (
              <p className="text-xs text-[var(--color-text-muted)] italic">
                Querying live inventory and forecast engines...
              </p>
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="border-t border-[var(--color-border)] pt-3 flex gap-2"
          >
            <label htmlFor="ai-question-input" className="sr-only">
              Ask MediBridge AI a question
            </label>
            <input
              id="ai-question-input"
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about shortages, expiry, transfers, procurement..."
              className={INPUT_CLASS}
            />
            <Button type="submit" variant="secondary" disabled={asking || !question.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </Card>
      </aside>
    </div>
  );
}
