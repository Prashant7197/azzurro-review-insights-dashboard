// Mirrors backend/app/schemas.py

export type Sentiment = 'positive' | 'neutral' | 'mixed' | 'negative'
export type Polarity = 'positive' | 'negative'
export type Direction = 'up' | 'down' | 'flat' | null
export type Origin = 'file_import' | 'automatic' | 'demo'

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export interface Property {
  id: number
  name: string
  slug: string
  booking_url: string | null
  aliases: string[]
  review_count: number
}

export interface Period {
  start: string
  end: string
  avg_rating: number | null
  review_count: number
  is_partial: boolean
}

export interface SentimentSplit {
  analysed: number
  positive: number
  neutral: number
  mixed: number
  negative: number
  positive_pct: number | null
  neutral_pct: number | null
  mixed_pct: number | null
  negative_pct: number | null
}

export interface Summary {
  as_of: string
  timezone: string
  property_id: number | null
  contains_synthetic: boolean
  current_week: Period
  previous_week: Period
  rating_difference: number | null
  rating_pct_change: number | null
  direction: Direction
  current_week_sentiment: SentimentSplit
  previous_week_sentiment: SentimentSplit
  total_reviews: number
  overall_avg_rating: number | null
}

export interface PropertyPerformance {
  property_id: number
  name: string
  slug: string
  avg_rating: number | null
  review_count: number
  current_week_avg: number | null
  current_week_count: number
  previous_week_avg: number | null
  previous_week_count: number
  rating_difference: number | null
  rating_pct_change: number | null
  direction: Direction
  sentiment: SentimentSplit
}

export interface PropertyAnalytics {
  date_from: string
  date_to: string
  as_of: string
  contains_synthetic: boolean
  properties: PropertyPerformance[]
}

export interface TrendPoint {
  period_start: string
  period_end: string
  is_partial: boolean
  review_count: number
  avg_rating: number | null
  positive: number
  neutral: number
  mixed: number
  negative: number
  positive_pct: number | null
  negative_pct: number | null
}

export interface Trend {
  granularity: 'day' | 'week'
  date_from: string
  date_to: string
  property_id: number | null
  contains_synthetic: boolean
  totals: { review_count: number; avg_rating: number | null; sentiment: SentimentSplit }
  points: TrendPoint[]
}

export interface TopicStat {
  topic: string
  label: string
  mention_count: number
  mention_pct: number | null
  complaint_count: number
  complaint_pct: number | null
  complaint_share_of_mentions: number | null
  share_of_complaining_reviews: number | null
  negative_reviews_mentioning: number
  pct_of_negative_reviews: number | null
  praise_count: number
  praise_pct: number | null
}

export interface Topics {
  date_from: string
  date_to: string
  property_id: number | null
  total_reviews: number
  negative_reviews: number
  complaining_reviews: number
  contains_synthetic: boolean
  topics: TopicStat[]
}

export interface ReviewTopic {
  topic: string
  label: string
  polarity: Polarity
}

export interface Review {
  id: number
  property_id: number
  property_name: string
  review_date: string
  score: number
  title: string | null
  liked_text: string | null
  disliked_text: string | null
  reviewer_name: string | null
  reviewer_country: string | null
  traveler_type: string | null
  room_type: string | null
  language: string | null
  source: string
  external_id: string | null
  is_synthetic: boolean
  sentiment: Sentiment | null
  sentiment_score: number | null
  topics: ReviewTopic[]
}

export interface RunError {
  row: number | null
  field: string | null
  message: string
}

export interface CollectionRun {
  id: number
  source: string
  origin: Origin
  property_id: number | null
  status: 'running' | 'succeeded' | 'partial' | 'failed' | 'rejected'
  triggered_by: string
  file_name: string | null
  started_at: string
  finished_at: string | null
  records_received: number
  inserted: number
  updated: number
  duplicates: number
  failed: number
  watermark: string | null
  errors: RunError[]
}

export interface CollectionSummary {
  total_reviews: number
  reviews_by_origin: Record<Origin, number>
  last_successful_run: CollectionRun | null
  last_successful_import: CollectionRun | null
  last_successful_collection: CollectionRun | null
  totals: { runs: number; records_received: number; inserted: number; updated: number; duplicates: number; failed: number }
}

export interface SourceStatus {
  source: string
  origin: Origin
  enabled: boolean
  configured: boolean
  reason: string | null
}

export type PreviewStatus = 'new' | 'update' | 'duplicate' | 'invalid'

export interface PreviewRow {
  row: number
  status: PreviewStatus
  property_id: number | null
  property_name: string | null
  review_date: string | null
  score: number | null
  title: string | null
  liked_text: string | null
  disliked_text: string | null
  reviewer_country: string | null
  errors: { field: string | null; message: string }[]
}

export interface ImportPreview {
  file_name: string
  total_rows: number
  valid: number
  new: number
  updates: number
  duplicates: number
  invalid: number
  truncated: boolean
  rows: PreviewRow[]
}
