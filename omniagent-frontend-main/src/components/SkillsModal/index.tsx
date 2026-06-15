'use client';

import React, { useState, useEffect, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import PrivateSkillsPanel from './PrivateSkillsPanel';
import RegisterSkillTab from './RegisterSkillTab';
import {
  HiX,
  HiSearch,
  HiCheck,
  HiChevronLeft,
  HiChevronRight,
  HiTag,
  HiArrowUp,
  HiLockClosed,
  HiLockOpen,
} from 'react-icons/hi';
import type { SkillLockStatus } from '@src/types/skills';

export interface Skill {
  id: string;
  name: string;
  description: string;
  category?: string;
  tags?: string[];
  updated_at?: string;
  author?: string;
  version?: string;
}

interface SkillsModalProps {
  isOpen: boolean;
  onClose: () => void;
  availableSkills: Skill[];
  selectedSkillIds: string[];
  onSave: (selectedIds: string[]) => void;
  isLoading?: boolean;
  isReadOnly?: boolean;
  readOnlyMessage?: string;
  lockStatus?: SkillLockStatus;
  onLock?: (selectedIds: string[]) => Promise<void>; // Pass current selection to lock
  onUnlock?: () => Promise<void>;
  isLocking?: boolean;
  canLock?: boolean;
  agentName?: string;
  showPrivateSkillsTabs?: boolean;
}

export default function SkillsModal({
  isOpen,
  onClose,
  availableSkills,
  selectedSkillIds,
  onSave,
  isLoading = false,
  isReadOnly = false,
  readOnlyMessage = 'These skills are configured by administrators. Contact your admin to request changes.',
  lockStatus,
  onLock,
  onUnlock,
  isLocking = false,
  canLock = false,
  agentName,
  showPrivateSkillsTabs = true,
}: SkillsModalProps) {
  type SkillsTab = 'public' | 'private' | 'register';
  const [activeTab, setActiveTab] = useState<SkillsTab>('public');
  const [searchQuery, setSearchQuery] = useState('');
  const [localSelectedIds, setLocalSelectedIds] =
    useState<string[]>(selectedSkillIds);
  const [isSaving, setIsSaving] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [expandedDescriptions, setExpandedDescriptions] = useState<Set<string>>(
    new Set(),
  );
  const [pageJumpInput, setPageJumpInput] = useState('');
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const skillsPerPage = 25;

  const normalizedAvailableSkills = useMemo(() => {
    const uniqueById = availableSkills.reduce((acc, skill) => {
      const normalizedId = String(skill.id).trim();
      if (!normalizedId || acc.has(normalizedId)) {
        return acc;
      }

      acc.set(normalizedId, {
        ...skill,
        id: normalizedId,
      });
      return acc;
    }, new Map<string, Skill>());

    return Array.from(uniqueById.values());
  }, [availableSkills]);

  const normalizedSelectedIds = useMemo(
    () =>
      Array.from(
        new Set(
          localSelectedIds
            .map((id) => String(id).trim())
            .filter((id) => id.length > 0),
        ),
      ),
    [localSelectedIds],
  );

  const normalizedSelectedIdSet = useMemo(
    () => new Set(normalizedSelectedIds),
    [normalizedSelectedIds],
  );

  useEffect(() => {
    setMounted(true);
    return () => setMounted(false);
  }, []);

  useEffect(() => {
    setLocalSelectedIds(selectedSkillIds.map((id) => String(id)));
  }, [selectedSkillIds]);

  useEffect(() => {
    if (!isOpen) {
      setSearchQuery('');
      setCurrentPage(1);
      setPageJumpInput('');
      setActiveTab('public');
    }
  }, [isOpen]);

  useEffect(() => {
    if (!showPrivateSkillsTabs && activeTab !== 'public') {
      setActiveTab('public');
    }
  }, [showPrivateSkillsTabs, activeTab]);

  // Body scroll lock
  useEffect(() => {
    if (!isOpen || !mounted) return undefined;

    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setLocalSelectedIds(selectedSkillIds.map((id) => String(id)));
        onClose();
      }
      if ((e.metaKey || e.ctrlKey) && e.key === 'f') {
        e.preventDefault();
        const searchInput = document.querySelector(
          'input[type="text"]',
        ) as HTMLInputElement;
        searchInput?.focus();
      }
    };

    window.addEventListener('keydown', handleKeyDown);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = originalOverflow;
    };
  }, [isOpen, mounted, selectedSkillIds, onClose]);

  // Filter skills by search (name, description, tags)
  const filteredSkills = useMemo(() => {
    if (!searchQuery.trim()) return normalizedAvailableSkills;

    const query = searchQuery.toLowerCase();
    return normalizedAvailableSkills.filter(
      (skill) =>
        skill.name.toLowerCase().includes(query) ||
        skill.description.toLowerCase().includes(query) ||
        skill.category?.toLowerCase().includes(query) ||
        skill.tags?.some((tag) => tag.toLowerCase().includes(query)),
    );
  }, [normalizedAvailableSkills, searchQuery]);

  // Sort: selected skills first, then unselected
  const sortedSkills = useMemo(() => {
    const selected = filteredSkills.filter((skill) =>
      normalizedSelectedIdSet.has(skill.id),
    );
    const unselected = filteredSkills.filter(
      (skill) => !normalizedSelectedIdSet.has(skill.id),
    );
    return [...selected, ...unselected];
  }, [filteredSkills, normalizedSelectedIdSet]);

  // Separate selected and unselected for display
  const selectedSkills = sortedSkills.filter((skill) =>
    normalizedSelectedIdSet.has(skill.id),
  );
  const unselectedSkills = sortedSkills.filter(
    (skill) => !normalizedSelectedIdSet.has(skill.id),
  );

  const missingSelectedIds = useMemo(() => {
    const availableSkillIds = new Set(
      normalizedAvailableSkills.map((skill) => skill.id),
    );
    // Exclude portal: IDs — they belong to the Private Skills tab, not here
    return normalizedSelectedIds.filter(
      (skillId) =>
        !skillId.startsWith('portal:') && !availableSkillIds.has(skillId),
    );
  }, [normalizedAvailableSkills, normalizedSelectedIds]);

  // Pagination for unselected skills only
  const totalPages = Math.ceil(unselectedSkills.length / skillsPerPage);
  const paginatedUnselectedSkills = unselectedSkills.slice(
    (currentPage - 1) * skillsPerPage,
    currentPage * skillsPerPage,
  );

  // Reset to page 1 when search changes
  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery]);

  const scrollToTop = () => {
    scrollContainerRef.current?.scrollTo({
      top: 0,
      behavior: 'smooth',
    });
  };

  const toggleSkill = (skillId: string) => {
    if (isReadOnly || lockStatus?.is_locked) {
      if (lockStatus?.is_locked) {
        console.log(
          `Cannot toggle skill: Configuration locked by ${lockStatus.locked_by || 'administrator'}`,
        );
      }
      return;
    }

    const normalizedSkillId = String(skillId);
    setLocalSelectedIds((prev) => {
      const normalized = prev.map((id) => String(id));
      return normalized.includes(normalizedSkillId)
        ? normalized.filter((id) => id !== normalizedSkillId)
        : [...normalized, normalizedSkillId];
    });
  };

  const handleSave = async () => {
    if (lockStatus?.is_locked) {
      alert(
        `Cannot save: Configuration is locked by ${lockStatus.locked_by || 'administrator'}. Please unlock first.`,
      );
      return;
    }

    setIsSaving(true);
    try {
      await onSave(normalizedSelectedIds);
      onClose();
    } catch (error: any) {
      console.error('Error saving skills:', error);
      alert(error?.message || 'Failed to save skills. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleCancel = () => {
    setLocalSelectedIds(selectedSkillIds.map((id) => String(id)));
    onClose();
  };

  if (!isOpen || !mounted) return null;

  // Only count public (non-portal) selections for the Public Skills tab display
  const selectedCount = normalizedSelectedIds.filter(
    (id) => !id.startsWith('portal:'),
  ).length;
  const totalCount = normalizedAvailableSkills.length;

  const renderSkillCard = (skill: Skill, isSelected: boolean) => {
    const isExpanded = expandedDescriptions.has(skill.id);
    const toggleDescription = (e: React.MouseEvent) => {
      e.stopPropagation();
      setExpandedDescriptions((prev) => {
        const newSet = new Set(prev);
        if (newSet.has(skill.id)) {
          newSet.delete(skill.id);
        } else {
          newSet.add(skill.id);
        }
        return newSet;
      });
    };

    return (
      <button
        key={skill.id}
        onClick={() => toggleSkill(skill.id)}
        disabled={isLoading || isReadOnly || lockStatus?.is_locked}
        className={`relative p-4 rounded-lg border-2 transition-all duration-200 text-left group ${
          isSelected
            ? 'border-grab-green bg-grab-green/5 shadow-sm'
            : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-grab-green/50 hover:shadow-md'
        } ${isLoading || isReadOnly || lockStatus?.is_locked ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
      >
        {/* Checkbox Badge and Lock Indicator */}
        <div className="absolute top-3 right-3 flex items-center gap-2">
          {/* Lock badge for individual locked items */}
          {lockStatus?.is_locked && isSelected && (
            <span
              className="inline-flex items-center px-1.5 py-0.5 text-xs font-medium rounded-md bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 border border-orange-200 dark:border-orange-700"
              title={`Locked by ${lockStatus.locked_by || 'administrator'}`}
            >
              <HiLockClosed className="w-3 h-3" />
            </span>
          )}

          {/* Checkbox */}
          <div
            className={`w-5 h-5 rounded border-2 transition-all duration-200 flex items-center justify-center ${
              isSelected
                ? 'bg-grab-green border-grab-green'
                : 'bg-white dark:bg-gray-700 border-gray-300 dark:border-gray-600 group-hover:border-grab-green'
            }`}
          >
            {isSelected && <HiCheck className="w-3.5 h-3.5 text-white" />}
          </div>
        </div>

        {/* Skill Content */}
        <div className="pr-8">
          <h4 className="font-semibold text-sm text-gray-900 dark:text-white mb-1 line-clamp-2">
            {skill.name}
          </h4>

          <p
            className={`text-xs text-gray-600 dark:text-gray-400 mb-1 leading-relaxed ${!isExpanded ? 'line-clamp-2' : ''}`}
          >
            {skill.description}
          </p>

          {skill.description && skill.description.length > 80 && (
            <span
              onClick={toggleDescription}
              className="text-xs text-blue-600 dark:text-blue-400 hover:underline mb-2 cursor-pointer inline-block"
            >
              {isExpanded ? 'Show less' : 'Show more'}
            </span>
          )}

          {/* Tags */}
          {skill.tags && skill.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-2">
              {skill.tags.slice(0, 3).map((tag, idx) => (
                <span
                  key={idx}
                  className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded bg-grab-green/10 text-grab-green border border-grab-green/20"
                >
                  <HiTag className="w-2.5 h-2.5" />
                  {tag}
                </span>
              ))}
              {skill.tags.length > 3 && (
                <span
                  className="px-2 py-0.5 text-[10px] font-medium text-gray-500 dark:text-gray-400 cursor-help"
                  title={skill.tags.slice(3).join(', ')}
                >
                  +{skill.tags.length - 3} more
                </span>
              )}
            </div>
          )}

          {/* Metadata */}
          <div className="flex items-center gap-3 text-[10px] text-gray-500 dark:text-gray-400 mt-2 pt-2 border-t border-gray-100 dark:border-gray-700">
            {skill.updated_at && (
              <span>
                Updated {new Date(skill.updated_at).toLocaleDateString()}
              </span>
            )}
            {skill.author && (
              <span className="truncate">by {skill.author}</span>
            )}
            {skill.version && <span>v{skill.version}</span>}
          </div>
        </div>
      </button>
    );
  };

  const modalContent = (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-sm animate-backdrop-in"
        style={{ zIndex: 999999 }}
        onClick={handleCancel}
      />

      {/* Modal */}
      <div
        className="fixed inset-0 flex items-center justify-center p-4 overflow-hidden pointer-events-none skills-modal"
        style={{ zIndex: 1000000 }}
      >
        <div
          className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-6xl max-h-[90vh] flex flex-col animate-modal-in pointer-events-auto"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Header */}
          <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 rounded-t-2xl flex-shrink-0">
            <div className="flex-1">
              <h2 className="text-lg font-bold text-gray-900 dark:text-white">
                Skills Library
                {activeTab !== 'register' && lockStatus?.is_locked && (
                  <span className="ml-2 text-xs font-normal text-orange-600 dark:text-orange-400 bg-orange-50 dark:bg-orange-900/20 px-2 py-0.5 rounded inline-flex items-center gap-1">
                    <HiLockClosed className="w-3 h-3" />
                    Locked
                  </span>
                )}
                {activeTab !== 'register' &&
                  isReadOnly &&
                  !lockStatus?.is_locked && (
                    <span className="ml-2 text-xs font-normal text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/20 px-2 py-0.5 rounded">
                      View Only
                    </span>
                  )}
              </h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                {activeTab === 'register'
                  ? 'Register a private skill from GitLab.'
                  : lockStatus?.is_locked
                    ? `Locked by ${lockStatus.locked_by || 'administrator'} - Use unlock button to modify`
                    : isReadOnly
                      ? readOnlyMessage
                      : 'Select skills to enhance your agent'}
              </p>
            </div>

            {/* Lock/Unlock Button */}
            {activeTab !== 'register' && canLock && onLock && onUnlock && (
              <button
                onClick={() =>
                  lockStatus?.is_locked ? onUnlock() : onLock(localSelectedIds)
                }
                disabled={isLocking}
                className={`p-2 rounded-lg transition-all duration-200 hover:shadow-sm active:scale-95 flex items-center gap-2 ${
                  lockStatus?.is_locked
                    ? 'text-orange-600 dark:text-orange-400 hover:bg-orange-100 dark:hover:bg-orange-900/30 border border-orange-200 dark:border-orange-700'
                    : 'text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 border border-gray-200 dark:border-gray-600'
                }`}
                title={
                  lockStatus?.is_locked
                    ? 'Unlock skills configuration'
                    : 'Lock current skills configuration'
                }
              >
                {isLocking ? (
                  <span className="animate-spin">⟳</span>
                ) : lockStatus?.is_locked ? (
                  <HiLockClosed className="w-5 h-5" />
                ) : (
                  <HiLockOpen className="w-5 h-5" />
                )}
                <span className="text-xs font-medium hidden sm:inline">
                  {isLocking
                    ? 'Processing...'
                    : lockStatus?.is_locked
                      ? 'Unlock'
                      : 'Lock'}
                </span>
              </button>
            )}

            <button
              onClick={handleCancel}
              className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors ml-2"
              title="Close (Esc)"
            >
              <HiX className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            </button>
          </div>

          {/* Lock Banner - Orange styling matching MCP pattern */}
          {activeTab !== 'register' && lockStatus?.is_locked && (
            <div className="px-6 py-3 bg-orange-50 dark:bg-orange-900/20 border-b border-orange-200 dark:border-orange-700">
              <div className="flex items-center gap-2">
                <HiLockClosed className="w-4 h-4 text-orange-600 dark:text-orange-400" />
                <span className="text-sm font-medium text-orange-800 dark:text-orange-300">
                  Skills configuration is locked by{' '}
                  {lockStatus.locked_by || 'administrator'}
                </span>
                {lockStatus.locked_at && (
                  <span className="text-xs text-orange-600 dark:text-orange-400">
                    ({new Date(lockStatus.locked_at).toLocaleString()})
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Tab Bar */}
          <div className="flex border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 flex-shrink-0">
            {(
              [
                {
                  id: 'public',
                  label: 'Public Skills',
                  icon: '🌐',
                  visible: true,
                },
                {
                  id: 'private',
                  label: 'Private Skills',
                  icon: '🔒',
                  visible: showPrivateSkillsTabs,
                },
                {
                  id: 'register',
                  label: 'Register Skill',
                  icon: '➕',
                  visible: showPrivateSkillsTabs,
                },
              ] as const
            )
              .filter((tab) => tab.visible)
              .map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-6 py-3 text-sm font-medium transition-all border-b-2 flex items-center gap-2 ${
                    activeTab === tab.id
                      ? 'border-grab-green text-grab-green'
                      : 'border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300 hover:border-gray-300 dark:hover:border-gray-600'
                  }`}
                >
                  <span>{tab.icon}</span>
                  {tab.label}
                </button>
              ))}
          </div>

          {/* Public Skills Tab */}
          {activeTab === 'public' && (
            <>
              {/* Search Bar */}
              <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700 flex-shrink-0 bg-gray-50 dark:bg-gray-800/50">
                {/* Skills Available Pill */}
                <div className="flex justify-center mb-3">
                  <div className="px-4 py-1.5 rounded-full bg-grab-green/10 border border-grab-green/20">
                    <span className="text-sm font-semibold text-grab-green">
                      {totalCount} Skills Available
                    </span>
                  </div>
                </div>

                <div className="relative">
                  <HiSearch className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
                  <input
                    type="text"
                    placeholder="Search by name, description, or tags..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white placeholder-gray-500 dark:placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-grab-green focus:border-transparent transition-all"
                  />
                </div>
              </div>

              {/* Skills Content */}
              <div
                ref={scrollContainerRef}
                className="flex-1 overflow-y-auto px-6 py-4 min-h-0 relative"
              >
                {isLoading ? (
                  <div className="flex items-center justify-center py-12">
                    <div className="animate-spin w-8 h-8 border-4 border-grab-green border-t-transparent rounded-full"></div>
                  </div>
                ) : filteredSkills.length === 0 ? (
                  <div className="text-center py-12">
                    <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-gray-100 dark:bg-gray-700 flex items-center justify-center">
                      <HiSearch className="w-8 h-8 text-gray-400" />
                    </div>
                    <p className="text-gray-500 dark:text-gray-400 font-medium">
                      {searchQuery
                        ? 'No skills found matching your search'
                        : 'No skills available'}
                    </p>
                    {searchQuery && (
                      <button
                        onClick={() => setSearchQuery('')}
                        className="mt-3 text-sm text-grab-green hover:underline"
                      >
                        Clear search
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="space-y-6">
                    {/* Selected Skills Section */}
                    {selectedCount > 0 && (
                      <div>
                        <div className="flex items-center gap-3 mb-4">
                          <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wide">
                            Selected Skills
                          </h3>
                          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700"></div>
                          <span className="text-xs font-medium text-grab-green bg-grab-green/10 px-2 py-1 rounded">
                            {selectedCount}{' '}
                            {selectedCount === 1 ? 'skill' : 'skills'}
                          </span>
                        </div>
                        {missingSelectedIds.length > 0 && (
                          <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-700 dark:bg-amber-900/20 dark:text-amber-200">
                            {missingSelectedIds.length} selected{' '}
                            {missingSelectedIds.length === 1
                              ? 'skill is'
                              : 'skills are'}{' '}
                            not in the current library listing.
                          </div>
                        )}
                        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                          {selectedSkills.map((skill) =>
                            renderSkillCard(skill, true),
                          )}
                          {missingSelectedIds.map((skillId) =>
                            renderSkillCard(
                              {
                                id: skillId,
                                name: `Unknown Skill (${skillId})`,
                                description:
                                  'This skill is selected but missing from the current Skills Library metadata.',
                              },
                              true,
                            ),
                          )}
                        </div>
                      </div>
                    )}

                    {/* Visual Separator */}
                    {selectedCount > 0 && unselectedSkills.length > 0 && (
                      <div className="relative py-4">
                        <div className="absolute inset-0 flex items-center">
                          <div className="w-full border-t-2 border-dashed border-gray-300 dark:border-gray-600"></div>
                        </div>
                        <div className="relative flex justify-center">
                          <span className="px-4 bg-white dark:bg-gray-800 text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wider">
                            All Skills
                          </span>
                        </div>
                      </div>
                    )}

                    {/* Unselected Skills Section */}
                    {unselectedSkills.length > 0 && (
                      <div>
                        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                          {paginatedUnselectedSkills.map((skill) =>
                            renderSkillCard(skill, false),
                          )}
                        </div>

                        {/* Pagination */}
                        {totalPages > 1 && (
                          <div className="flex items-center justify-center gap-6 mt-6 pt-6 border-t border-gray-200 dark:border-gray-700">
                            {/* Skill Range Display */}
                            <div className="text-sm text-gray-600 dark:text-gray-400">
                              {(currentPage - 1) * skillsPerPage + 1}-
                              {Math.min(
                                currentPage * skillsPerPage,
                                unselectedSkills.length,
                              )}{' '}
                              of {unselectedSkills.length} skills
                            </div>

                            {/* Pagination Controls */}
                            <div className="flex items-center gap-3">
                              <button
                                onClick={() =>
                                  setCurrentPage((p) => Math.max(1, p - 1))
                                }
                                disabled={currentPage === 1}
                                className="p-2 rounded-full border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                              >
                                <HiChevronLeft className="w-4 h-4 text-gray-600 dark:text-gray-400" />
                              </button>

                              <div className="flex items-center gap-2">
                                {Array.from(
                                  { length: Math.min(5, totalPages) },
                                  (_, i) => {
                                    let pageNum;
                                    if (totalPages <= 5) {
                                      pageNum = i + 1;
                                    } else if (currentPage <= 3) {
                                      pageNum = i + 1;
                                    } else if (currentPage >= totalPages - 2) {
                                      pageNum = totalPages - 4 + i;
                                    } else {
                                      pageNum = currentPage - 2 + i;
                                    }

                                    return (
                                      <button
                                        key={pageNum}
                                        onClick={() => setCurrentPage(pageNum)}
                                        className={`w-8 h-8 rounded-full text-sm font-medium transition-colors ${
                                          currentPage === pageNum
                                            ? 'bg-grab-green text-white'
                                            : 'border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700'
                                        }`}
                                      >
                                        {pageNum}
                                      </button>
                                    );
                                  },
                                )}
                              </div>

                              <button
                                onClick={() =>
                                  setCurrentPage((p) =>
                                    Math.min(totalPages, p + 1),
                                  )
                                }
                                disabled={currentPage === totalPages}
                                className="p-2 rounded-full border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                              >
                                <HiChevronRight className="w-4 h-4 text-gray-600 dark:text-gray-400" />
                              </button>
                            </div>

                            {/* Go to Page Input and Back to Top */}
                            <div className="flex items-center gap-6">
                              <div className="flex items-center gap-2.5">
                                <span className="text-sm text-gray-600 dark:text-gray-400">
                                  Go to
                                </span>
                                <input
                                  type="text"
                                  inputMode="numeric"
                                  pattern="[0-9]*"
                                  value={pageJumpInput}
                                  onChange={(e) => {
                                    const { value } = e.target;
                                    if (value === '' || /^\d+$/.test(value)) {
                                      setPageJumpInput(value);
                                    }
                                  }}
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter') {
                                      const pageNum = parseInt(
                                        pageJumpInput,
                                        10,
                                      );
                                      if (
                                        pageNum >= 1 &&
                                        pageNum <= totalPages
                                      ) {
                                        setCurrentPage(pageNum);
                                        setPageJumpInput('');
                                      }
                                    }
                                  }}
                                  placeholder=""
                                  className="w-10 h-10 text-sm text-center rounded-full border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-grab-green focus:border-transparent transition-all"
                                />
                                <span className="text-sm text-gray-600 dark:text-gray-400">
                                  Page
                                </span>
                              </div>

                              {/* Back to Top Button */}
                              <button
                                onClick={scrollToTop}
                                className="group p-1.5 rounded-full bg-grab-green/10 hover:bg-grab-green text-grab-green hover:text-white border border-grab-green/20 hover:border-grab-green transition-all flex items-center gap-0 hover:gap-1.5 overflow-hidden hover:px-3"
                                title="Back to Top"
                              >
                                <HiArrowUp className="w-3.5 h-3.5 flex-shrink-0" />
                                <span className="text-xs font-medium whitespace-nowrap max-w-0 group-hover:max-w-xs transition-all duration-200 overflow-hidden opacity-0 group-hover:opacity-100">
                                  Top
                                </span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {/* Private Skills Tab */}
          {showPrivateSkillsTabs && activeTab === 'private' && (
            <PrivateSkillsPanel
              agentName={agentName}
              selectedIds={localSelectedIds}
              onToggle={toggleSkill}
              isReadOnly={isReadOnly}
              lockStatus={lockStatus}
            />
          )}

          {/* Shared footer — Cancel + Save for public and private tabs */}
          {(activeTab === 'public' || activeTab === 'private') && (
            <div className="px-6 py-3 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 rounded-b-2xl flex-shrink-0">
              <div className="flex items-center justify-end">
                <div className="flex items-center gap-2.5">
                  <button
                    onClick={handleCancel}
                    disabled={isSaving}
                    className="px-4 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 transition-all font-medium disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {isReadOnly ? 'Close' : 'Cancel'}
                  </button>
                  {!isReadOnly && (
                    <button
                      onClick={handleSave}
                      disabled={isSaving || lockStatus?.is_locked}
                      className="px-4 py-2 text-sm rounded-lg bg-grab-green hover:bg-grab-green/90 text-white font-medium transition-all shadow-sm hover:shadow disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-1.5"
                    >
                      {isSaving ? (
                        <>
                          <div className="animate-spin w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full"></div>
                          <span>Saving...</span>
                        </>
                      ) : (
                        <>
                          <HiCheck className="w-4 h-4" />
                          <span>Save Skills</span>
                        </>
                      )}
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Register Skill Tab */}
          {showPrivateSkillsTabs && activeTab === 'register' && (
            <RegisterSkillTab
              agentName={agentName}
              onSuccess={() => setActiveTab('private')}
            />
          )}
        </div>
      </div>

      {/* Custom CSS for Enterprise Green colors */}
      <style
        dangerouslySetInnerHTML={{
          __html: `
        .skills-modal .border-grab-green {
          border-color: #00B14F !important;
        }
        .skills-modal .bg-grab-green {
          background-color: #00B14F !important;
        }
        .skills-modal .bg-grab-green\\/5 {
          background-color: rgba(0, 177, 79, 0.05) !important;
        }
        .skills-modal .bg-grab-green\\/10 {
          background-color: rgba(0, 177, 79, 0.1) !important;
        }
        .skills-modal .hover\\:bg-grab-green\\/90:hover {
          background-color: rgba(0, 177, 79, 0.9) !important;
        }
        .skills-modal .hover\\:border-grab-green\\/50:hover {
          border-color: rgba(0, 177, 79, 0.5) !important;
        }
        .skills-modal .border-grab-green\\/20 {
          border-color: rgba(0, 177, 79, 0.2) !important;
        }
        .skills-modal .text-grab-green {
          color: #00B14F !important;
        }
        .skills-modal .hover\\:border-grab-green:hover {
          border-color: #00B14F !important;
        }
        .skills-modal .ring-grab-green {
          --tw-ring-color: #00B14F;
        }
        .skills-modal .focus\\:ring-grab-green:focus {
          --tw-ring-color: #00B14F;
        }
      `,
        }}
      />
    </>
  );

  return createPortal(modalContent, document.body);
}
