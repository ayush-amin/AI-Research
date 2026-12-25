package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/alicebob/miniredis/v2"
	"github.com/ayush-amin/go-boilerplate/internal/config"
	"github.com/ayush-amin/go-boilerplate/internal/model"
	"github.com/ayush-amin/go-boilerplate/internal/repository"
	"github.com/ayush-amin/go-boilerplate/internal/server"
	"github.com/redis/go-redis/v9"
	"github.com/rs/zerolog"
)

func newTestService(t *testing.T, aiHandler http.HandlerFunc) *ResearchService {
	t.Helper()

	ai := httptest.NewServer(aiHandler)
	t.Cleanup(ai.Close)

	redisClient := redis.NewClient(&redis.Options{Addr: miniredis.RunT(t).Addr()})
	t.Cleanup(func() { _ = redisClient.Close() })

	logger := zerolog.Nop()
	srv := &server.Server{Logger: &logger, Redis: redisClient}
	repo := repository.NewResearchRepository(srv, time.Hour)

	return NewResearchService(srv, repo, config.AIConfig{BaseURL: ai.URL + "/", RequestTimeoutSec: 5})
}

func TestStartResearch(t *testing.T) {
	const ts = `"timestamp":"2026-01-01T00:00:00Z"`

	tests := []struct {
		name       string
		statusCode int
		body       string
		wantStatus model.ResearchStatus
		wantLast   string
		wantReport bool
	}{
		{
			name:       "completed stream stores the report",
			statusCode: http.StatusOK,
			body: `{"type":"planning_started","status":"running","message":"planning",` + ts + `}` + "\n" +
				`{"type":"completed","status":"completed","message":"done",` + ts + `,"report":{"title":"Report"}}` + "\n",
			wantStatus: model.ResearchStatusCompleted,
			wantLast:   "completed",
			wantReport: true,
		},
		{
			name:       "last event without a trailing newline is kept",
			statusCode: http.StatusOK,
			body:       `{"type":"completed","status":"partial","message":"done",` + ts + `,"report":{"title":"Report"}}`,
			wantStatus: model.ResearchStatusPartial,
			wantLast:   "completed",
			wantReport: true,
		},
		{
			name:       "ai service error fails the session",
			statusCode: http.StatusInternalServerError,
			body:       "boom",
			wantStatus: model.ResearchStatusFailed,
			wantLast:   "failed",
		},
		{
			name:       "invalid event fails the session",
			statusCode: http.StatusOK,
			body:       "not json\n",
			wantStatus: model.ResearchStatusFailed,
			wantLast:   "failed",
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			svc := newTestService(t, func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(tt.statusCode)
				_, _ = w.Write([]byte(tt.body))
			})

			ctx := context.Background()
			created, err := svc.CreateSession(ctx, "Impact of AI on hospital triage", "")
			if err != nil {
				t.Fatalf("create session: %v", err)
			}
			svc.StartResearch(created.SessionID, created.Query)

			session := waitForEvent(t, svc, created.SessionID, tt.wantLast)
			if session.Status != tt.wantStatus {
				t.Errorf("status = %q, want %q", session.Status, tt.wantStatus)
			}
			if got := session.Report != nil; got != tt.wantReport {
				t.Errorf("has report = %v, want %v", got, tt.wantReport)
			}
			if session.CompletedAt == nil {
				t.Error("completed_at is not set")
			}
		})
	}
}

func TestGetSessionNotFound(t *testing.T) {
	svc := newTestService(t, func(http.ResponseWriter, *http.Request) {})

	if _, err := svc.GetSession(context.Background(), "missing"); err == nil {
		t.Fatal("expected an error for a missing session")
	}
}

func waitForEvent(t *testing.T, svc *ResearchService, sessionID, eventType string) *model.ResearchSession {
	t.Helper()

	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		session, err := svc.GetSession(context.Background(), sessionID)
		if err != nil {
			t.Fatalf("get session: %v", err)
		}
		if n := len(session.Events); n > 0 && session.Events[n-1].Type == eventType {
			return session
		}
		time.Sleep(10 * time.Millisecond)
	}

	t.Fatalf("event %q was not stored in time", eventType)
	return nil
}
