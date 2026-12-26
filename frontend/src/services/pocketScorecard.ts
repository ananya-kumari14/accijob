import type { BallEvent, MatchScorecard, MatchSummary } from '../types/match'

const DB_NAME = 'krikbuzz_pocket_scorecard'
const STORE_NAME = 'snapshots'
const SCHEMA_VERSION = 1
const MAX_CACHED_BALLS = 30

export interface PocketScorecardSnapshot {
  matchId: string
  cycleId: number
  lastAppliedSeq: number
  innings: number
  match: MatchSummary
  scorecard: MatchScorecard | null
  recentBalls: BallEvent[]
  savedAt: string
  schemaVersion: number
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'))
      return
    }
    const req = indexedDB.open(DB_NAME, SCHEMA_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: 'matchId' })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error ?? new Error('Failed to open IndexedDB'))
  })
}

/**
 * Atomically persist public match snapshot and its sequence number together.
 * Never stores auth tokens, emails, passwords, or private prediction/chat data.
 */
export async function savePocketSnapshot(snapshot: {
  match: MatchSummary
  scorecard: MatchScorecard | null
  balls: BallEvent[]
  lastAppliedSeq: number
}): Promise<void> {
  try {
    const db = await openDatabase()
    const record: PocketScorecardSnapshot = {
      matchId: snapshot.match.id,
      cycleId: snapshot.match.cycleId,
      lastAppliedSeq: snapshot.lastAppliedSeq,
      innings: snapshot.match.innings,
      match: snapshot.match,
      scorecard: snapshot.scorecard,
      recentBalls: snapshot.balls.slice(-MAX_CACHED_BALLS),
      savedAt: new Date().toISOString(),
      schemaVersion: SCHEMA_VERSION,
    }
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      tx.objectStore(STORE_NAME).put(record)
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error ?? new Error('Failed to save snapshot'))
    })
    db.close()
  } catch {
    // Gracefully ignore storage errors; online app remains fully usable.
  }
}

export async function loadPocketSnapshot(
  matchId: string,
): Promise<PocketScorecardSnapshot | null> {
  try {
    const db = await openDatabase()
    const record = await new Promise<PocketScorecardSnapshot | undefined>(
      (resolve, reject) => {
        const tx = db.transaction(STORE_NAME, 'readonly')
        const req = tx.objectStore(STORE_NAME).get(matchId)
        req.onsuccess = () => resolve(req.result as PocketScorecardSnapshot | undefined)
        req.onerror = () => reject(req.error ?? new Error('Failed to read snapshot'))
      },
    )
    db.close()
    if (!record || record.schemaVersion !== SCHEMA_VERSION) {
      return null
    }
    if (
      typeof record.lastAppliedSeq !== 'number' ||
      !record.match ||
      record.match.id !== matchId
    ) {
      return null
    }
    return record
  } catch {
    return null
  }
}
