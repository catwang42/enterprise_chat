import React, { useState, useEffect, useCallback } from 'react';
import {
  MagnifyingGlassIcon,
  ChatBubbleLeftRightIcon,
  LightBulbIcon,
  PlusIcon,
  XMarkIcon,
  ChevronUpIcon,
  CheckCircleIcon,
  MapPinIcon,
  TrashIcon,
  HandThumbUpIcon,
  ClockIcon,
  ChatBubbleLeftIcon,
  ArrowPathIcon,
} from '@heroicons/react/24/outline';
import {
  HandThumbUpIcon as HandThumbUpSolidIcon,
  CheckCircleIcon as CheckCircleSolidIcon,
  MapPinIcon as MapPinSolidIcon,
} from '@heroicons/react/24/solid';
import { getUserInfo } from '@utils/auth';
import {
  funnelyticsGet,
  funnelyticsPost,
  funnelyticsDelete,
  funnelytticsPatch,
} from '../utils/apiHelpers';

type Tab = 'qa' | 'features';

interface FaqQuestion {
  id: number;
  title: string;
  body: string;
  asked_by: string;
  is_pinned: boolean;
  is_resolved: boolean;
  answer_count: number;
  created_at: string | null;
  updated_at: string | null;
}

interface FaqAnswer {
  id: number;
  body: string;
  answered_by: string;
  is_accepted: boolean;
  created_at: string | null;
}

interface FeatureRequest {
  id: number;
  title: string;
  description: string | null;
  requested_by: string;
  status: string;
  vote_count: number;
  has_voted: boolean;
  created_at: string | null;
  updated_at: string | null;
}

const STATUS_STYLES: Record<string, string> = {
  open: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
  planned: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300',
  in_progress:
    'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-300',
  completed:
    'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-300',
  declined: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300',
};

function formatDate(dateString: string | null): string {
  if (!dateString) return '';
  try {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch {
    return dateString;
  }
}

function timeAgo(dateString: string | null): string {
  if (!dateString) return '';
  const date = new Date(dateString);
  const now = new Date();
  const seconds = Math.floor((now.getTime() - date.getTime()) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(dateString);
}

export default function FAQPage() {
  const [activeTab, setActiveTab] = useState<Tab>('qa');
  const [currentUsername, setCurrentUsername] = useState('');

  useEffect(() => {
    getUserInfo()
      .then((userInfo) => {
        if (userInfo.authenticated) {
          setCurrentUsername(userInfo.username || '');
        }
      })
      .catch(console.error);
  }, []);

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      <div className="max-w-5xl mx-auto px-6 py-8">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-gray-100 mb-2">
            Community
          </h1>
          <p className="text-gray-600 dark:text-gray-400">
            Ask questions, share knowledge, and request features for Funnelytics
          </p>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-gray-200 dark:border-gray-700 mb-6">
          <button
            onClick={() => setActiveTab('qa')}
            className={`flex items-center gap-2 px-6 py-3 text-sm font-semibold border-b-2 transition-colors ${
              activeTab === 'qa'
                ? 'border-green-600 text-green-700 dark:text-green-400'
                : 'border-transparent text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'
            }`}
          >
            <ChatBubbleLeftRightIcon className="w-5 h-5" />
            Q&A Forum
          </button>
          <button
            onClick={() => setActiveTab('features')}
            className={`flex items-center gap-2 px-6 py-3 text-sm font-semibold border-b-2 transition-colors ${
              activeTab === 'features'
                ? 'border-green-600 text-green-700 dark:text-green-400'
                : 'border-transparent text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'
            }`}
          >
            <LightBulbIcon className="w-5 h-5" />
            Feature Requests
          </button>
        </div>

        {activeTab === 'qa' ? (
          <QATab currentUsername={currentUsername} />
        ) : (
          <FeatureRequestsTab currentUsername={currentUsername} />
        )}
      </div>
    </div>
  );
}

// ─── Q&A Tab ─────────────────────────────────────────────────────────────────

function QATab({ currentUsername }: { currentUsername: string }) {
  const [questions, setQuestions] = useState<FaqQuestion[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [showAskModal, setShowAskModal] = useState(false);
  const [expandedQuestionId, setExpandedQuestionId] = useState<number | null>(
    null,
  );
  const [answers, setAnswers] = useState<Record<number, FaqAnswer[]>>({});
  const [answerText, setAnswerText] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const pageSize = 15;

  const fetchQuestions = useCallback(async () => {
    setIsLoading(true);
    try {
      const params = new URLSearchParams({
        page: page.toString(),
        page_size: pageSize.toString(),
      });
      if (searchTerm) params.set('search', searchTerm);

      const response = await funnelyticsGet(
        `/api/funnelytics/faq/questions?${params}`,
      );
      if (!response.ok) throw new Error('Failed to fetch questions');
      const data = await response.json();
      if (data.success) {
        setQuestions(data.questions);
        setTotal(data.total);
      }
    } catch (err) {
      console.error('Error fetching questions:', err);
    } finally {
      setIsLoading(false);
    }
  }, [page, searchTerm]);

  useEffect(() => {
    fetchQuestions();
  }, [fetchQuestions]);

  useEffect(() => {
    setPage(1);
  }, [searchTerm]);

  const fetchAnswers = async (questionId: number) => {
    try {
      const response = await funnelyticsGet(
        `/api/funnelytics/faq/questions/${questionId}`,
      );
      if (!response.ok) throw new Error('Failed to fetch answers');
      const data = await response.json();
      if (data.success) {
        setAnswers((prev) => ({ ...prev, [questionId]: data.answers }));
      }
    } catch (err) {
      console.error('Error fetching answers:', err);
    }
  };

  const toggleExpand = (questionId: number) => {
    if (expandedQuestionId === questionId) {
      setExpandedQuestionId(null);
    } else {
      setExpandedQuestionId(questionId);
      if (!answers[questionId]) {
        fetchAnswers(questionId);
      }
    }
    setAnswerText('');
  };

  const submitAnswer = async (questionId: number) => {
    if (!answerText.trim()) return;
    setIsSubmitting(true);
    try {
      const response = await funnelyticsPost(
        `/api/funnelytics/faq/questions/${questionId}/answers`,
        { body: answerText.trim() },
      );
      if (!response.ok) throw new Error('Failed to submit answer');
      setAnswerText('');
      await fetchAnswers(questionId);
      setQuestions((prev) =>
        prev.map((q) =>
          q.id === questionId
            ? { ...q, answer_count: (q.answer_count || 0) + 1 }
            : q,
        ),
      );
    } catch (err) {
      console.error('Error submitting answer:', err);
      alert('Failed to submit answer');
    } finally {
      setIsSubmitting(false);
    }
  };

  const togglePin = async (questionId: number) => {
    try {
      const response = await funnelytticsPatch(
        `/api/funnelytics/faq/questions/${questionId}/pin`,
      );
      if (!response.ok) throw new Error('Failed to toggle pin');
      const data = await response.json();
      setQuestions((prev) =>
        prev.map((q) =>
          q.id === questionId ? { ...q, is_pinned: data.is_pinned } : q,
        ),
      );
    } catch (err) {
      console.error('Error toggling pin:', err);
    }
  };

  const toggleResolve = async (questionId: number) => {
    try {
      const response = await funnelytticsPatch(
        `/api/funnelytics/faq/questions/${questionId}/resolve`,
      );
      if (!response.ok) throw new Error('Failed to toggle resolve');
      const data = await response.json();
      setQuestions((prev) =>
        prev.map((q) =>
          q.id === questionId ? { ...q, is_resolved: data.is_resolved } : q,
        ),
      );
    } catch (err) {
      console.error('Error toggling resolve:', err);
    }
  };

  const deleteQuestion = async (questionId: number) => {
    if (!window.confirm('Are you sure you want to delete this question?'))
      return;
    try {
      const response = await funnelyticsDelete(
        `/api/funnelytics/faq/questions/${questionId}`,
      );
      if (!response.ok) throw new Error('Failed to delete question');
      setQuestions((prev) => prev.filter((q) => q.id !== questionId));
      setTotal((prev) => prev - 1);
    } catch (err) {
      console.error('Error deleting question:', err);
      alert('Failed to delete question');
    }
  };

  const deleteAnswer = async (answerId: number, questionId: number) => {
    if (!window.confirm('Are you sure you want to delete this answer?')) return;
    try {
      const response = await funnelyticsDelete(
        `/api/funnelytics/faq/answers/${answerId}`,
      );
      if (!response.ok) throw new Error('Failed to delete answer');
      setAnswers((prev) => ({
        ...prev,
        [questionId]: (prev[questionId] || []).filter((a) => a.id !== answerId),
      }));
      setQuestions((prev) =>
        prev.map((q) =>
          q.id === questionId
            ? { ...q, answer_count: Math.max((q.answer_count || 0) - 1, 0) }
            : q,
        ),
      );
    } catch (err) {
      console.error('Error deleting answer:', err);
      alert('Failed to delete answer');
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  return (
    <>
      {/* Search + Ask */}
      <div className="flex items-center gap-4 mb-6">
        <div className="flex-1 relative">
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            type="text"
            placeholder="Search questions..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-10 pr-4 py-2.5 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100"
          />
        </div>
        <button
          onClick={() => setShowAskModal(true)}
          className="flex items-center gap-2 px-5 py-2.5 bg-green-600 text-white font-semibold rounded-lg hover:bg-green-700 transition-colors shadow-sm"
        >
          <PlusIcon className="w-5 h-5" />
          Ask a Question
        </button>
      </div>

      {/* Questions List */}
      {isLoading ? (
        <div className="flex items-center justify-center py-16">
          <ArrowPathIcon className="w-8 h-8 text-gray-400 animate-spin" />
        </div>
      ) : questions.length === 0 ? (
        <div className="text-center py-16">
          <ChatBubbleLeftRightIcon className="w-16 h-16 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
            {searchTerm ? 'No questions found' : 'No questions yet'}
          </h3>
          <p className="text-gray-500 dark:text-gray-400">
            {searchTerm
              ? 'Try adjusting your search'
              : 'Be the first to ask a question!'}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {questions.map((question) => (
            <div
              key={question.id}
              className={`bg-white dark:bg-gray-800 rounded-lg border shadow-sm transition-all ${
                question.is_pinned
                  ? 'border-yellow-300 dark:border-yellow-700 ring-1 ring-yellow-200 dark:ring-yellow-800'
                  : 'border-gray-200 dark:border-gray-700'
              }`}
            >
              {/* Question Header */}
              <button
                onClick={() => toggleExpand(question.id)}
                className="w-full text-left px-5 py-4"
              >
                <div className="flex items-start gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1 flex-wrap">
                      {question.is_pinned && (
                        <MapPinSolidIcon className="w-4 h-4 text-yellow-500 flex-shrink-0" />
                      )}
                      {question.is_resolved && (
                        <CheckCircleSolidIcon className="w-4 h-4 text-green-500 flex-shrink-0" />
                      )}
                      <h3 className="font-semibold text-gray-900 dark:text-gray-100 truncate">
                        {question.title}
                      </h3>
                    </div>
                    <p className="text-sm text-gray-500 dark:text-gray-400 line-clamp-1">
                      {question.body}
                    </p>
                    <div className="flex items-center gap-4 mt-2 text-xs text-gray-400 dark:text-gray-500">
                      <span>{question.asked_by}</span>
                      <span>{timeAgo(question.created_at)}</span>
                      <span className="flex items-center gap-1">
                        <ChatBubbleLeftIcon className="w-3.5 h-3.5" />
                        {question.answer_count || 0}
                      </span>
                    </div>
                  </div>
                  <ChevronUpIcon
                    className={`w-5 h-5 text-gray-400 flex-shrink-0 transition-transform ${
                      expandedQuestionId === question.id ? '' : 'rotate-180'
                    }`}
                  />
                </div>
              </button>

              {/* Expanded Content */}
              {expandedQuestionId === question.id && (
                <div className="border-t border-gray-200 dark:border-gray-700">
                  {/* Full Question Body */}
                  <div className="px-5 py-4 bg-gray-50 dark:bg-gray-800/50">
                    <p className="text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
                      {question.body}
                    </p>
                    {/* Question Actions */}
                    <div className="flex items-center gap-2 mt-3">
                      {currentUsername && (
                        <button
                          onClick={() => togglePin(question.id)}
                          className={`flex items-center gap-1 px-2.5 py-1 text-xs rounded-md transition-colors ${
                            question.is_pinned
                              ? 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400'
                              : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400 hover:bg-gray-200'
                          }`}
                        >
                          {question.is_pinned ? (
                            <MapPinSolidIcon className="w-3.5 h-3.5" />
                          ) : (
                            <MapPinIcon className="w-3.5 h-3.5" />
                          )}
                          {question.is_pinned ? 'Unpin' : 'Pin'}
                        </button>
                      )}
                      {currentUsername === question.asked_by && (
                        <>
                          <button
                            onClick={() => toggleResolve(question.id)}
                            className={`flex items-center gap-1 px-2.5 py-1 text-xs rounded-md transition-colors ${
                              question.is_resolved
                                ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                                : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400 hover:bg-gray-200'
                            }`}
                          >
                            {question.is_resolved ? (
                              <CheckCircleSolidIcon className="w-3.5 h-3.5" />
                            ) : (
                              <CheckCircleIcon className="w-3.5 h-3.5" />
                            )}
                            {question.is_resolved ? 'Resolved' : 'Mark Resolved'}
                          </button>
                          <button
                            onClick={() => deleteQuestion(question.id)}
                            className="flex items-center gap-1 px-2.5 py-1 text-xs rounded-md bg-gray-100 text-red-600 dark:bg-gray-700 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
                          >
                            <TrashIcon className="w-3.5 h-3.5" />
                            Delete
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {/* Answers */}
                  <div className="px-5 py-3 space-y-3">
                    {(answers[question.id] || []).length === 0 ? (
                      <p className="text-sm text-gray-400 dark:text-gray-500 italic py-2">
                        No answers yet. Be the first to help!
                      </p>
                    ) : (
                      (answers[question.id] || []).map((answer) => (
                        <div
                          key={answer.id}
                          className="pl-4 border-l-2 border-green-300 dark:border-green-700"
                        >
                          <p className="text-sm text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
                            {answer.body}
                          </p>
                          <div className="flex items-center gap-3 mt-1.5 text-xs text-gray-400 dark:text-gray-500">
                            <span className="font-medium">
                              {answer.answered_by}
                            </span>
                            <span>{timeAgo(answer.created_at)}</span>
                            {currentUsername === answer.answered_by && (
                              <button
                                onClick={() =>
                                  deleteAnswer(answer.id, question.id)
                                }
                                className="text-red-500 hover:text-red-700 transition-colors"
                              >
                                Delete
                              </button>
                            )}
                          </div>
                        </div>
                      ))
                    )}

                    {/* Answer Form */}
                    {currentUsername && (
                      <div className="pt-3 border-t border-gray-100 dark:border-gray-700">
                        <textarea
                          value={answerText}
                          onChange={(e) => setAnswerText(e.target.value)}
                          placeholder="Write your answer..."
                          rows={3}
                          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 resize-none"
                        />
                        <div className="flex justify-end mt-2">
                          <button
                            onClick={() => submitAnswer(question.id)}
                            disabled={!answerText.trim() || isSubmitting}
                            className="px-4 py-1.5 text-sm bg-green-600 text-white rounded-md hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                          >
                            {isSubmitting ? 'Posting...' : 'Post Answer'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 mt-6">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Previous
          </button>
          <span className="text-sm text-gray-600 dark:text-gray-400">
            Page {page} of {totalPages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages}
            className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Next
          </button>
        </div>
      )}

      {/* Ask Question Modal */}
      {showAskModal && (
        <AskQuestionModal
          onClose={() => setShowAskModal(false)}
          onSubmit={() => {
            setShowAskModal(false);
            fetchQuestions();
          }}
        />
      )}
    </>
  );
}

function AskQuestionModal({
  onClose,
  onSubmit,
}: {
  onClose: () => void;
  onSubmit: () => void;
}) {
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!title.trim() || !body.trim()) return;
    setIsSubmitting(true);
    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/faq/questions',
        { title: title.trim(), body: body.trim() },
      );
      if (!response.ok) throw new Error('Failed to create question');
      onSubmit();
    } catch (err) {
      console.error('Error creating question:', err);
      alert('Failed to create question');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Ask a Question
          </h2>
          <button
            onClick={onClose}
            className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
          >
            <XMarkIcon className="w-5 h-5" />
          </button>
        </div>
        <div className="px-6 py-4 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Title
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="What's your question?"
              maxLength={500}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Details
            </label>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Provide more context about your question..."
              rows={5}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 resize-none"
            />
          </div>
        </div>
        <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-700 dark:text-gray-300 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-600 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={!title.trim() || !body.trim() || isSubmitting}
            className="px-4 py-2 text-sm bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {isSubmitting ? 'Posting...' : 'Post Question'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Feature Requests Tab ────────────────────────────────────────────────────

function FeatureRequestsTab({
  currentUsername,
}: {
  currentUsername: string;
}) {
  const [requests, setRequests] = useState<FeatureRequest[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [sortBy, setSortBy] = useState<'votes' | 'newest'>('votes');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [showSubmitModal, setShowSubmitModal] = useState(false);

  const pageSize = 15;

  const fetchRequests = useCallback(async () => {
    setIsLoading(true);
    try {
      const params = new URLSearchParams({
        sort: sortBy,
        page: page.toString(),
        page_size: pageSize.toString(),
      });
      const response = await funnelyticsGet(
        `/api/funnelytics/feature-requests?${params}`,
      );
      if (!response.ok) throw new Error('Failed to fetch feature requests');
      const data = await response.json();
      if (data.success) {
        setRequests(data.feature_requests);
        setTotal(data.total);
      }
    } catch (err) {
      console.error('Error fetching feature requests:', err);
    } finally {
      setIsLoading(false);
    }
  }, [sortBy, page]);

  useEffect(() => {
    fetchRequests();
  }, [fetchRequests]);

  useEffect(() => {
    setPage(1);
  }, [sortBy]);

  const toggleVote = async (requestId: number) => {
    try {
      const response = await funnelyticsPost(
        `/api/funnelytics/feature-requests/${requestId}/vote`,
      );
      if (!response.ok) throw new Error('Failed to toggle vote');
      const data = await response.json();
      setRequests((prev) =>
        prev.map((r) =>
          r.id === requestId
            ? {
                ...r,
                has_voted: data.has_voted,
                vote_count: data.vote_count,
              }
            : r,
        ),
      );
    } catch (err) {
      console.error('Error toggling vote:', err);
    }
  };

  const deleteRequest = async (requestId: number) => {
    if (
      !window.confirm(
        'Are you sure you want to delete this feature request?',
      )
    )
      return;
    try {
      const response = await funnelyticsDelete(
        `/api/funnelytics/feature-requests/${requestId}`,
      );
      if (!response.ok) throw new Error('Failed to delete');
      setRequests((prev) => prev.filter((r) => r.id !== requestId));
      setTotal((prev) => prev - 1);
    } catch (err) {
      console.error('Error deleting feature request:', err);
      alert('Failed to delete feature request');
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  return (
    <>
      {/* Controls */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <span className="text-sm text-gray-500 dark:text-gray-400">
            Sort by:
          </span>
          <button
            onClick={() => setSortBy('votes')}
            className={`px-3 py-1.5 text-sm rounded-md transition-colors ${
              sortBy === 'votes'
                ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400 font-semibold'
                : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400 hover:bg-gray-200'
            }`}
          >
            Top Voted
          </button>
          <button
            onClick={() => setSortBy('newest')}
            className={`px-3 py-1.5 text-sm rounded-md transition-colors ${
              sortBy === 'newest'
                ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400 font-semibold'
                : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400 hover:bg-gray-200'
            }`}
          >
            Newest
          </button>
        </div>
        <button
          onClick={() => setShowSubmitModal(true)}
          className="flex items-center gap-2 px-5 py-2.5 bg-green-600 text-white font-semibold rounded-lg hover:bg-green-700 transition-colors shadow-sm"
        >
          <PlusIcon className="w-5 h-5" />
          Submit Request
        </button>
      </div>

      {/* Feature Requests List */}
      {isLoading ? (
        <div className="flex items-center justify-center py-16">
          <ArrowPathIcon className="w-8 h-8 text-gray-400 animate-spin" />
        </div>
      ) : requests.length === 0 ? (
        <div className="text-center py-16">
          <LightBulbIcon className="w-16 h-16 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
            No feature requests yet
          </h3>
          <p className="text-gray-500 dark:text-gray-400">
            Be the first to suggest a new feature!
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {requests.map((request) => (
            <div
              key={request.id}
              className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm px-5 py-4 flex items-start gap-4"
            >
              {/* Vote Button */}
              <button
                onClick={() => toggleVote(request.id)}
                className={`flex flex-col items-center min-w-[56px] py-2 px-3 rounded-lg transition-all ${
                  request.has_voted
                    ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 ring-1 ring-green-300 dark:ring-green-700'
                    : 'bg-gray-50 dark:bg-gray-700 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-600'
                }`}
              >
                {request.has_voted ? (
                  <HandThumbUpSolidIcon className="w-5 h-5 mb-0.5" />
                ) : (
                  <HandThumbUpIcon className="w-5 h-5 mb-0.5" />
                )}
                <span className="text-sm font-bold">{request.vote_count}</span>
              </button>

              {/* Content */}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1 flex-wrap">
                  <h3 className="font-semibold text-gray-900 dark:text-gray-100">
                    {request.title}
                  </h3>
                  <span
                    className={`px-2 py-0.5 text-xs font-medium rounded-full ${STATUS_STYLES[request.status] || STATUS_STYLES.open}`}
                  >
                    {request.status.replace('_', ' ')}
                  </span>
                </div>
                {request.description && (
                  <p className="text-sm text-gray-600 dark:text-gray-400 line-clamp-2 mb-2">
                    {request.description}
                  </p>
                )}
                <div className="flex items-center gap-4 text-xs text-gray-400 dark:text-gray-500">
                  <span>{request.requested_by}</span>
                  <span className="flex items-center gap-1">
                    <ClockIcon className="w-3.5 h-3.5" />
                    {timeAgo(request.created_at)}
                  </span>
                  {currentUsername === request.requested_by && (
                    <button
                      onClick={() => deleteRequest(request.id)}
                      className="text-red-500 hover:text-red-700 transition-colors flex items-center gap-1"
                    >
                      <TrashIcon className="w-3.5 h-3.5" />
                      Delete
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 mt-6">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Previous
          </button>
          <span className="text-sm text-gray-600 dark:text-gray-400">
            Page {page} of {totalPages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages}
            className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Next
          </button>
        </div>
      )}

      {/* Submit Feature Request Modal */}
      {showSubmitModal && (
        <SubmitFeatureRequestModal
          onClose={() => setShowSubmitModal(false)}
          onSubmit={() => {
            setShowSubmitModal(false);
            fetchRequests();
          }}
        />
      )}
    </>
  );
}

function SubmitFeatureRequestModal({
  onClose,
  onSubmit,
}: {
  onClose: () => void;
  onSubmit: () => void;
}) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!title.trim()) return;
    setIsSubmitting(true);
    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/feature-requests',
        {
          title: title.trim(),
          description: description.trim() || null,
        },
      );
      if (!response.ok) throw new Error('Failed to create feature request');
      onSubmit();
    } catch (err) {
      console.error('Error creating feature request:', err);
      alert('Failed to create feature request');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Submit Feature Request
          </h2>
          <button
            onClick={onClose}
            className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
          >
            <XMarkIcon className="w-5 h-5" />
          </button>
        </div>
        <div className="px-6 py-4 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Feature Title
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="What feature would you like?"
              maxLength={500}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Description{' '}
              <span className="text-gray-400 font-normal">(optional)</span>
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the feature and why it would be useful..."
              rows={5}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 resize-none"
            />
          </div>
        </div>
        <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-700 dark:text-gray-300 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-600 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={!title.trim() || isSubmitting}
            className="px-4 py-2 text-sm bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {isSubmitting ? 'Submitting...' : 'Submit Request'}
          </button>
        </div>
      </div>
    </div>
  );
}
