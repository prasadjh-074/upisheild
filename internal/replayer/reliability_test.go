package replayer

import (
	"context"
	"sync"
	"testing"
	"time"
	"upishield/internal/flags"
)

type gateSink struct{ gate chan struct{} }

func (s gateSink) Send(ctx context.Context, f flags.IncomingFlag) error {
	select {
	case <-s.gate:
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}
func TestDefaultQueueBurstBackpressureNoLoss(t *testing.T) {
	gate := make(chan struct{})
	a := NewAsyncSink(context.Background(), gateSink{gate}, DefaultQueueCapacity)
	done := make(chan struct{})
	go func() {
		defer close(done)
		for i := 0; i < 1100; i++ {
			if !a.TrySend(flags.IncomingFlag{}) {
				t.Error("admission lost")
			}
		}
		a.Close()
	}()
	select {
	case <-done:
		t.Fatal("overflow did not apply backpressure")
	case <-time.After(30 * time.Millisecond):
	}
	close(gate)
	select {
	case <-done:
	case <-time.After(3 * time.Second):
		t.Fatal("drain hung")
	}
	q, ok, r, f, d := a.Counts()
	if q != 1100 || ok != 1100 || r != 0 || f != 0 || d != 0 {
		t.Fatalf("counts %d %d %d %d %d", q, ok, r, f, d)
	}
}
func TestQueueCancellationAndConcurrentShutdown(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	a := NewAsyncSink(ctx, gateSink{make(chan struct{})}, 1)
	a.TrySend(flags.IncomingFlag{})
	a.TrySend(flags.IncomingFlag{})
	pending := make(chan bool)
	go func() { pending <- a.TrySend(flags.IncomingFlag{}) }()
	cancel()
	select {
	case ok := <-pending:
		if ok {
			t.Fatal("cancelled admission accepted")
		}
	case <-time.After(time.Second):
		t.Fatal("admission hung")
	}
	var wg sync.WaitGroup
	for i := 0; i < 10; i++ {
		wg.Add(1)
		go func() { defer wg.Done(); a.Close() }()
	}
	wg.Wait()
	if a.TrySend(flags.IncomingFlag{}) {
		t.Fatal("accepted after close")
	}
	q, ok, r, f, d := a.Counts()
	if q != ok+r+f || d != 2 {
		t.Fatalf("unaccounted outcomes %d %d %d %d %d", q, ok, r, f, d)
	}
}
func TestQueueConcurrentProducersAndClose(t *testing.T) {
	gate := make(chan struct{})
	close(gate)
	a := NewAsyncSink(context.Background(), gateSink{gate}, 2)
	var wg sync.WaitGroup
	for i := 0; i < 16; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 100; j++ {
				a.TrySend(flags.IncomingFlag{})
			}
		}()
	}
	a.Close()
	wg.Wait()
	q, ok, r, f, d := a.Counts()
	if q != ok+r+f || q+d != 1600 {
		t.Fatal("accounting mismatch")
	}
}

func TestCloseUnblocksPendingAdmissionThenDrains(t *testing.T) {
	gate := make(chan struct{})
	a := NewAsyncSink(context.Background(), gateSink{gate}, 1)
	a.TrySend(flags.IncomingFlag{})
	a.TrySend(flags.IncomingFlag{})
	pending := make(chan bool)
	go func() { pending <- a.TrySend(flags.IncomingFlag{}) }()
	done := make(chan struct{})
	go func() { a.Close(); close(done) }()
	select {
	case ok := <-pending:
		if ok {
			t.Fatal("admission during shutdown")
		}
	case <-time.After(time.Second):
		t.Fatal("pending producer not released")
	}
	close(gate)
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("drain did not finish")
	}
	q, ok, r, f, d := a.Counts()
	if q != 2 || ok != 2 || r != 0 || f != 0 || d != 1 {
		t.Fatalf("bad shutdown accounting %d %d %d %d %d", q, ok, r, f, d)
	}
}
