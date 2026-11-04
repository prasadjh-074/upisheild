package eventtime

import (
	"container/heap"
	"errors"
)

// ErrWatermarkBufferFull is returned without accepting the event. Callers must
// apply backpressure, increase the configured capacity, or close/flush the
// stream; the buffer never silently drops an on-time event.
var ErrWatermarkBufferFull = errors.New("event-time lateness buffer is full")

type transactionHeap []Transaction

func (h transactionHeap) Len() int { return len(h) }
func (h transactionHeap) Less(i, j int) bool {
	if h[i].Timestamp != h[j].Timestamp {
		return h[i].Timestamp < h[j].Timestamp
	}
	return h[i].SourceRowPosition < h[j].SourceRowPosition
}
func (h transactionHeap) Swap(i, j int) { h[i], h[j] = h[j], h[i] }
func (h *transactionHeap) Push(value any) {
	*h = append(*h, value.(Transaction))
}
func (h *transactionHeap) Pop() any {
	old := *h
	n := len(old)
	value := old[n-1]
	old[n-1] = Transaction{}
	*h = old[:n-1]
	return value
}

// WatermarkBuffer holds bounded out-of-order input until it falls behind the
// watermark maxSeenTimestamp-allowedLateness. It releases only timestamps
// strictly below the watermark, keeping equal-timestamp groups intact. Events
// at or behind the current watermark are counted as late and returned to the
// caller for a late-event report; they are never inserted into past graph state.
type WatermarkBuffer struct {
	pending           transactionHeap
	allowedLateness   int64
	maxBufferedEvents int
	maxSeenTimestamp  int64
	watermark         int64
	initialized       bool
	flushed           bool
	lateEvents        uint64
}

func NewWatermarkBuffer(allowedLatenessSeconds int64, maxBufferedEvents int) (*WatermarkBuffer, error) {
	if allowedLatenessSeconds < 0 {
		return nil, errors.New("allowed lateness must be non-negative")
	}
	if maxBufferedEvents <= 0 {
		return nil, errors.New("maximum buffered event count must be positive")
	}
	buffer := &WatermarkBuffer{
		allowedLateness:   allowedLatenessSeconds,
		maxBufferedEvents: maxBufferedEvents,
	}
	heap.Init(&buffer.pending)
	return buffer, nil
}

// Add accepts an event, returns all newly watermark-safe events in event-time
// order, and reports whether the supplied event was late. ErrWatermarkBufferFull
// leaves the event unaccepted so the caller can apply backpressure explicitly.
func (b *WatermarkBuffer) Add(tx Transaction) (ready []Transaction, late bool, err error) {
	if b.flushed {
		return nil, false, errors.New("cannot add events after watermark buffer flush")
	}
	if b.initialized && tx.Timestamp <= b.watermark {
		b.lateEvents++
		return nil, true, nil
	}
	if len(b.pending) >= b.maxBufferedEvents {
		return nil, false, ErrWatermarkBufferFull
	}
	if !b.initialized || tx.Timestamp > b.maxSeenTimestamp {
		b.maxSeenTimestamp = tx.Timestamp
		b.initialized = true
	}
	b.watermark = b.maxSeenTimestamp - b.allowedLateness
	heap.Push(&b.pending, tx)
	return b.popBeforeWatermark(), false, nil
}

func (b *WatermarkBuffer) popBeforeWatermark() []Transaction {
	ready := make([]Transaction, 0)
	for len(b.pending) > 0 && b.pending[0].Timestamp < b.watermark {
		ready = append(ready, heap.Pop(&b.pending).(Transaction))
	}
	return ready
}

// Flush releases the remaining end-of-stream events in deterministic order.
func (b *WatermarkBuffer) Flush() []Transaction {
	if b.flushed {
		return nil
	}
	b.flushed = true
	if b.initialized {
		b.watermark = b.maxSeenTimestamp
	}
	ready := make([]Transaction, 0, len(b.pending))
	for len(b.pending) > 0 {
		ready = append(ready, heap.Pop(&b.pending).(Transaction))
	}
	return ready
}

func (b *WatermarkBuffer) CurrentWatermark() (int64, bool) {
	return b.watermark, b.initialized
}

func (b *WatermarkBuffer) LateEvents() uint64 { return b.lateEvents }

func (b *WatermarkBuffer) PendingEvents() int { return len(b.pending) }

func (b *WatermarkBuffer) MaxBufferedEvents() int { return b.maxBufferedEvents }

func (b *WatermarkBuffer) AllowedLatenessSeconds() int64 { return b.allowedLateness }
