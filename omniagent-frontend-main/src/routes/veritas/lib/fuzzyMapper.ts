import Fuse from 'fuse.js';
import { ColumnMapping } from '../types';

// Module-level cache so repeated calls with the same Source B headers reuse the built index
const fuseCache = new Map<string, { fuse: Fuse<string>; targetMap: Map<string, string> }>();

function getFuseForTargets(sourceBHeaders: string[]) {
  const cacheKey = sourceBHeaders.join('\x00');
  const cached = fuseCache.get(cacheKey);
  if (cached) return cached;

  const targetMap = new Map<string, string>();
  sourceBHeaders.forEach(h => { targetMap.set(cleanStr(h), h); });

  const entry = {
    fuse: new Fuse(Array.from(targetMap.keys()), { includeScore: true, threshold: 0.4, distance: 100 }),
    targetMap,
  };
  fuseCache.set(cacheKey, entry);
  return entry;
}

/**
 * Cleans a string for better fuzzy matching.
 * Removes underscores, spaces, hyphens and converts to lowercase.
 * Also handles common Oracle/Financial abbreviations.
 */
export function cleanStr(s: string): string {
  const cleaned = s.toLowerCase()
    .replace(/[_ -]/g, '')
    .replace(/journal/g, 'je')
    .replace(/debit/g, 'dr')
    .replace(/credit/g, 'cr')
    .replace(/account/g, 'acc')
    .replace(/description/g, 'desc')
    .replace(/number/g, 'num')
    .replace(/amount/g, 'amt');
  return cleaned;
}

/**
 * Automatically maps columns from Source A to Source B using fuzzy matching.
 * Ported from the BRD's difflib logic but using Fuse.js for client-side execution.
 */
export function fuzzyMapColumns(
  sourceAHeaders: string[],
  sourceBHeaders: string[]
): ColumnMapping[] {
  const mappings: ColumnMapping[] = [];

  const { fuse, targetMap } = getFuseForTargets(sourceBHeaders);

  // Keep track of used targets to avoid duplicate mappings
  const usedTargets = new Set<string>();

  sourceAHeaders.forEach((source) => {
    const cleanedSource = cleanStr(source);

    // Search for the best match
    const results = fuse.search(cleanedSource);

    // Filter out already used targets from results
    const bestMatchResult = results.find((r) => !usedTargets.has(r.item));

    if (bestMatchResult && bestMatchResult.score !== undefined) {
      const bestMatchCleaned = bestMatchResult.item;
      const originalTarget = targetMap.get(bestMatchCleaned)!;

      // Fuse score is 0 for perfect match, 1 for no match.
      // Convert to confidence (1 for perfect match, 0 for no match).
      const confidence = 1 - bestMatchResult.score;

      mappings.push({
        sourceACol: source,
        sourceBCol: originalTarget,
        confidence: Math.round(confidence * 100) / 100,
        isJoinKey: false, // Default to false, user will select
        isEnabled: true,
      });

      usedTargets.add(bestMatchCleaned);
    } else {
      // No good match found
      mappings.push({
        sourceACol: source,
        sourceBCol: null,
        confidence: 0,
        isJoinKey: false,
        isEnabled: false,
      });
    }
  });

  return mappings;
}
