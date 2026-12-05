
export interface paths {
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/meta": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["meta_api_meta_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jd-missing": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jd_missing_api_jd_missing_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/status-counts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["status_counts_api_status_counts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/counts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["counts_api_counts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/facets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["facets_api_facets_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jobs_api_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/v2": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jobs_v2_api_jobs_v2_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/job": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["job_api_job_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/export.csv": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["export_filtered_api_export_csv_get"];
        put?: never;
        post: operations["export_selected_api_export_csv_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/analytics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["analytics_api_analytics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["set_status_api_status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/apply-desk": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["apply_desk_status_api_apply_desk_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/apply-desk/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["apply_desk_sync_api_apply_desk_sync_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/apply-desk/queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["apply_desk_enqueue_api_apply_desk_queue_post"];
        delete: operations["apply_desk_dequeue_api_apply_desk_queue_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/follow-up": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["set_follow_up_api_follow_up_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/status/bulk": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["set_status_bulk_api_status_bulk_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/intake": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["intake_api_intake_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/maintenance/promote-no-reply": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["promote_no_reply_api_maintenance_promote_no_reply_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["runs_api_runs_get"];
        put?: never;
        post: operations["start_run_api_runs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health/checks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["health_checks_api_health_checks_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/pack-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["pack_preview_api_runs_pack_preview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/live": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["runs_live_api_runs_live_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["run_status_api_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/checks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["run_checks_api_runs__run_id__checks_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/log": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["run_log_api_runs__run_id__log_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["run_events_api_runs__run_id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/log/full": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["run_log_full_api_runs__run_id__log_full_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/integrity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["integrity_api_integrity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["resume_run_api_runs__run_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auto-score": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["auto_score_api_auto_score_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scoring": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["scoring_api_scoring_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/import/fit-csv": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["import_fit_csv_api_import_fit_csv_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/import/scores-json": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["import_scores_json_api_import_scores_json_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jev/calls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jev_call_list_api_jev_calls_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jev/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jev_call_runs_api_jev_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jev/calls/{call_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jev_call_detail_api_jev_calls__call_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jev/job-calls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["jev_job_calls_api_jev_job_calls_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Analytics: {
            total: number;
            totals: {
                [key: string]: number;
            };
            live: number;
            no_reply_due: number;
            overdue: number;
            by_status: components["schemas"]["Bucket"][];
            by_board: components["schemas"]["Bucket"][];
            by_lane: components["schemas"]["Bucket"][];
            by_keyword: components["schemas"]["Bucket"][];
            by_month: components["schemas"]["Bucket"][];
            funnel: components["schemas"]["Funnel"];
            impact: components["schemas"]["Impact"];
            conversion: components["schemas"]["Conversion"];
            attention: components["schemas"]["Attention"];
            tracker: components["schemas"]["TrackerRow"][];
            promoted: number;
        };
        Attention: {
            stale_pending: number;
            missing_applied_at: number;
        };
        Body_import_fit_csv_api_import_fit_csv_post: {
            files: string[];
            unlock_live: boolean;
            dry_run: boolean;
        };
        Bucket: {
            key: string;
            n: number;
        };
        BulkItem: {
            base_url: string;
            ref_id: string;
            expected_status?: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered") | null;
        };
        BulkStatusBody: {
            items: components["schemas"]["BulkItem"][];
            status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
            unlock: "none" | "all";
        };
        BulkStatusResult: {
            updated: components["schemas"]["Moved"][];
            unchanged: components["schemas"]["JobKey"][];
            kept_locked: components["schemas"]["Kept"][];
            conflicts: components["schemas"]["Conflict"][];
            missing: components["schemas"]["JobKey"][];
        };
        Conflict: {
            base_url: string;
            ref_id: string;
            status: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered") | null;
            expected_status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
        };
        Conversion: {
            by_board: components["schemas"]["ConversionRow"][];
            by_lane: components["schemas"]["ConversionRow"][];
            by_level: components["schemas"]["ConversionRow"][];
            by_fit_band: components["schemas"]["ConversionRow"][];
        };
        ConversionRow: {
            key: string;
            applied: number;
            replied: number;
            interviews: number;
            reply_rate: number;
            interview_rate: number;
            low_n: boolean;
        };
        Criterion: {
            id: string;
            p: number | null;
            question: string;
            met: boolean;
        };
        DeskQueueBody: {
            base_url: string;
            ref_id: string;
            recipient: "hiring_manager" | "recruiter";
        };
        DeskStatus: {
            uid: string;
            state?: ("queued" | "grilling" | "drafted" | "done") | null;
            files: string[];
            result?: {
                [key: string]: unknown;
            } | null;
            old_dir?: string | null;
        };
        EvalRun: {
            name: string;
            splits: {
                [key: string]: components["schemas"]["EvalSplit"];
            };
        };
        EvalSplit: {
            jobs: number | null;
            precision: number | null;
            recall: number | null;
            flip_rate: number | null;
            fit_spearman: number | null;
            fs_accuracy: number | null;
            latency_median_s: number | null;
        };
        Evidence: {
            threshold: number;
            min_core: number;
            core: components["schemas"]["Criterion"][];
            context: components["schemas"]["Criterion"][];
            disqualifiers: components["schemas"]["Criterion"][];
            family: string | null;
            family_allowed: boolean | null;
            fit_level: number | null;
        };
        ExportBody: {
            items: components["schemas"]["JobKey"][];
        };
        Facets: {
            total: number;
            by_status: {
                [key: string]: number;
            };
            by_board: {
                [key: string]: number;
            };
            by_lane: {
                [key: string]: number;
            };
            by_category: {
                [key: string]: number;
            };
            by_decision: {
                [key: string]: number;
            };
            by_tier: {
                [key: string]: number;
            };
            by_flag?: {
                [key: string]: number;
            };
            tier_by_status?: {
                [key: string]: {
                    [key: string]: number;
                };
            };
            work_queue?: components["schemas"]["WorkQueue"] | null;
        };
        FollowUpBody: {
            base_url: string;
            ref_id: string;
            follow_up_on?: string | null;
            note: string;
            followed_up: boolean;
        };
        Funnel: {
            total: number;
            scored: number;
            accepted: number;
            applied: number;
            interview: number;
        };
        HTTPValidationError: {
            detail?: components["schemas"]["ValidationError"][];
        };
        HistoryEvent: {
            at: string;
            event: "first_seen" | "status" | "applied" | "interview" | "rejected" | "last_seen";
            from_status?: string | null;
            to_status?: string | null;
            forced?: boolean | null;
            by?: ("user" | "jev" | "import" | "system") | null;
            source: "logged" | "stamp";
        };
        Impact: {
            applications_per_week: components["schemas"]["WeekCount"][];
            applied: number;
            replied: number;
            reply_rate: number | null;
            interviews: number;
            interview_rate: number | null;
            days_to_decision_median: number | null;
            days_to_decision_n: number;
            jev_agreement: components["schemas"]["JevAgreement"];
            target_per_week: number;
            applied_this_week: number;
        };
        ImportResult: {
            dry_run: boolean;
            counts: {
                [key: string]: number;
            };
            log: string[];
        };
        IntakeBody: {
            urls: string;
        };
        IntakeItem: {
            url: string;
            outcome: string;
            status?: string | null;
            recommendation: string;
            reason: string;
        };
        IntakeResult: {
            items: components["schemas"]["IntakeItem"][];
            scoring: boolean;
        };
        Integrity: {
            health: ("ok" | "warn" | "fail") | null;
            checks: components["schemas"]["RunCheck"][];
        };
        JdMissing: {
            missing: number;
            pending: number;
            gave_up: number;
            by_source: {
                [key: string]: number;
            };
            by_error: {
                [key: string]: number;
            };
        };
        JevAgreement: {
            n: number;
            agree: number;
            rate: number | null;
            accept_but_passed: number;
            reject_but_kept: number;
        };
        JevCall: {
            id: number;
            run_id: string;
            base_url: string;
            ref_id: string;
            call_kind: "ad" | "fit" | "canary";
            question_set: "ad" | "fit";
            attempt: number;
            model: string;
            request_hash: string;
            answers: {
                [key: string]: unknown;
            };
            choice_probs: {
                [key: string]: {
                    [key: string]: number;
                };
            };
            title: string;
            company: string;
            source: string;
            category: string;
            desc_chars: number | null;
            desc_truncated: boolean | null;
            fs_roster: boolean | null;
            decision: ("accept" | "reject" | "unknown") | null;
            reason: string | null;
            anzsco_score: number | null;
            fit_level: number | null;
            fit_score: number | null;
            tier: ("top" | "highlight" | "review" | "below") | null;
            deciding_p: number | null;
            deciding_question: string | null;
            latency_ms: number | null;
            tokens: number | null;
            error_category: string;
            origin: "scorer" | "stats_backfill";
            created_at: string;
            flags?: ("near_threshold" | "fs_disagree" | "contradiction")[];
        };
        JevCallDetail: {
            call: components["schemas"]["JevCall"];
            pair: components["schemas"]["JevCall"] | null;
            questions: components["schemas"]["JevQuestion"][];
            threshold: number;
            flags: components["schemas"]["JobFlag"][];
            may_be_cut: boolean;
        };
        JevCallPage: {
            total: number;
            offset: number;
            limit: number;
            rows: components["schemas"]["JevCall"][];
            summary: components["schemas"]["JevCallSummary"];
        };
        JevCallSummary: {
            calls: number;
            jobs: number;
            decisions: {
                [key: string]: number;
            };
            tiers: {
                [key: string]: number;
            };
            errors: number;
            errors_by_category: {
                [key: string]: number;
            };
            latency_p50_ms: number | null;
            latency_p95_ms: number | null;
        };
        JevMeta: {
            threshold: number;
            min_core: number;
            model: string | null;
            allowed_families: string[];
        };
        JevQuestion: {
            id: string;
            group: "core" | "context" | "disqualifier" | "family" | "fs";
            label: string;
            p: number | null;
            choice: string | null;
            passes: boolean | null;
        };
        JevRunCalls: {
            run_id: string;
            calls: number;
            first_at: string;
            last_at: string;
            errors: number;
        };
        JobDetail: {
            base_url: string;
            ref_id: string;
            cluster: string;
            title: string;
            company: string;
            location: string;
            status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
            lock: ("protected" | "reviewed") | null;
            link: string;
            first_seen_at: string;
            last_seen_at: string;
            anzsco_score: number | null;
            fit_score: number | null;
            jev_decision: ("accept" | "reject" | "unknown") | null;
            jev_reason: string | null;
            jev_family: string | null;
            is_financial_services: boolean | null;
            lane: string | null;
            keyword: string | null;
            search_mode: string | null;
            applied_at: string | null;
            tier: "top" | "highlight" | "review" | "below";
            flags: components["schemas"]["JobFlag"][];
            description: string;
            fit_evidence: string | null;
            financial_services_source: string | null;
            jev_model: string | null;
            evidence: components["schemas"]["Evidence"] | null;
            history: components["schemas"]["HistoryEvent"][];
            metadata: {
                [key: string]: unknown;
            };
        };
        JobFlag: {
            flag: "near_threshold" | "fs_disagree" | "contradiction";
            run_id: string;
            detail: string;
        };
        JobKey: {
            base_url: string;
            ref_id: string;
        };
        JobPage: {
            total: number;
            offset: number;
            limit: number;
            rows: components["schemas"]["JobRow"][];
            tier_counts: {
                [key: string]: number;
            };
        };
        JobRow: {
            base_url: string;
            ref_id: string;
            cluster: string;
            title: string;
            company: string;
            location: string;
            status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
            lock: ("protected" | "reviewed") | null;
            link: string;
            first_seen_at: string;
            last_seen_at: string;
            anzsco_score: number | null;
            fit_score: number | null;
            jev_decision: ("accept" | "reject" | "unknown") | null;
            jev_reason: string | null;
            jev_family: string | null;
            is_financial_services: boolean | null;
            lane: string | null;
            keyword: string | null;
            search_mode: string | null;
            applied_at: string | null;
            tier: "top" | "highlight" | "review" | "below";
            flags: components["schemas"]["JobFlag"][];
        };
        Kept: {
            base_url: string;
            ref_id: string;
            status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
        };
        LogTail: {
            source: string;
            path: string | null;
            lines: string[];
        };
        Meta: {
            api_version: number;
            tiers: components["schemas"]["TierMeta"];
            statuses: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered")[];
            protected: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered")[];
            semi_protected: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered")[];
            allowed_forward: {
                [key: string]: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered")[];
            };
            user_forward: {
                [key: string]: ("New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered")[];
            };
            boards: string[];
            lanes: string[];
            categories: string[];
            run_categories: string[];
            no_reply_after_days: number;
            jev: components["schemas"]["JevMeta"];
            db_path: string;
        };
        Moved: {
            base_url: string;
            ref_id: string;
            from_status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
            to_status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
        };
        PackPreview: {
            statuses: string[];
            to_pack: number;
            with_status: number;
            in_waiting_packs: number;
            max_jobs: number;
            scorable: string[];
            locked: string[];
        };
        Preflight: {
            ok: boolean;
            problems: string[];
            key_loaded: boolean;
            waiting_packs: number;
            threshold: number;
            min_core: number;
        };
        PromoteResult: {
            promoted: number;
            keys: components["schemas"]["JobKey"][];
        };
        RunCheck: {
            check: string;
            severity: "ok" | "warn" | "fail";
            value: number | null;
            observed: string | null;
            threshold: string | null;
            detail: string;
            created_at: string;
        };
        RunEvent: {
            id: number;
            ts: string;
            step: string;
            level: "info" | "warn" | "error";
            message: string;
            counts: {
                [key: string]: unknown;
            };
        };
        RunEvents: {
            run_id: string;
            events: components["schemas"]["RunEvent"][];
            status_before: {
                [key: string]: number;
            } | null;
            status_after: {
                [key: string]: number;
            } | null;
            log_file: string | null;
        };
        RunHealth: {
            run_id: string | null;
            health: ("ok" | "warn" | "fail") | null;
            checks: components["schemas"]["RunCheck"][];
        };
        RunOut: {
            run_id: string;
            state: "queued" | "scraping" | "exporting" | "scoring" | "done" | "failed";
            owner_alive: boolean;
            started_at: string;
            updated_at: string;
            finished_at: string | null;
            error: string | null;
            failed_step: string | null;
            options: {
                [key: string]: unknown;
            };
            streams: {
                [key: string]: components["schemas"]["Stream"];
            };
            packs: string[];
            packed_jobs: number | null;
            scoring: components["schemas"]["Scoring"] | null;
            promoted_no_reply: number | null;
            health?: ("ok" | "warn" | "fail") | null;
            checks_warn: number;
            checks_fail: number;
            status_before?: {
                [key: string]: number;
            } | null;
            status_after?: {
                [key: string]: number;
            } | null;
        };
        RunStartBody: {
            mode: "run-all" | "auto-score";
            limit: number;
            parallel: number;
            max_queries: number;
            max_jobs: number;
            categories?: string[] | null;
            statuses?: string[] | null;
        };
        RunStarted: {
            run_id: string | null;
            log: string;
        };
        ScoresImportBody: {
            items: {
                [key: string]: unknown;
            }[];
            apply_status: boolean;
            dry_run: boolean;
        };
        ScoresImportResult: {
            dry_run: boolean;
            code: number;
            log: string;
        };
        Scoring: {
            state?: string | null;
            archived?: number | null;
            imported_jobs?: number | null;
            log?: string | null;
            scored?: number | null;
            total?: number | null;
            seconds?: number | null;
        };
        ScoringOverview: {
            preflight: components["schemas"]["Preflight"];
            eval_runs: components["schemas"]["EvalRun"][];
            reports: string[];
        };
        StatusBody: {
            base_url: string;
            ref_id: string;
            status: string;
            force: boolean;
        };
        StatusCount: {
            status: string;
            count: number;
        };
        StatusCounts: {
            total: number;
            statuses: components["schemas"]["StatusCount"][];
        };
        Stream: {
            state: string;
            attempts: number;
            new_jobs: number;
            seconds: number | null;
            log: string | null;
            progress: components["schemas"]["StreamProgress"] | null;
            found?: number | null;
            duplicates?: number | null;
            database?: string | null;
        };
        StreamProgress: {
            pct?: number | null;
            keyword_i?: number | null;
            keyword_n?: number | null;
            board?: string | null;
            eta?: string | null;
            phase?: string | null;
        };
        TierMeta: {
            high: number;
            mid: number;
        };
        TrackerRow: {
            base_url: string;
            ref_id: string;
            status: "New" | "Watch" | "Apply" | "In queue" | "Skip" | "Pending Review" | "Passed" | "Applied" | "Interview" | "Rejected" | "No Reply after applied" | "Likely Auto-Filtered";
            title: string;
            company: string;
            cluster: string;
            link: string;
            days_open: number | null;
            applied_at: string | null;
            stamp: "logged" | "estimated" | "";
            follow_up: "overdue 14d+" | "check 7d+" | "live" | "closed" | "ok";
            overdue: boolean;
            follow_up_on?: string | null;
            follow_up_note?: string | null;
            followed_up_at?: string | null;
        };
        ValidationError: {
            loc: (string | number)[];
            msg: string;
            type: string;
            input?: unknown;
            ctx?: Record<string, never>;
        };
        WeekCount: {
            week: string;
            count: number;
        };
        WorkQueue: {
            decide: number;
            decide_borderline: number;
            triage: number;
            follow_up: number;
            interview: number;
            follow_up_after_days: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    meta_api_meta_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Meta"];
                };
            };
        };
    };
    jd_missing_api_jd_missing_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JdMissing"];
                };
            };
        };
    };
    status_counts_api_status_counts_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StatusCounts"];
                };
            };
        };
    };
    counts_api_counts_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    facets_api_facets_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Facets"];
                };
            };
        };
    };
    jobs_api_jobs_get: {
        parameters: {
            query?: {
                v?: number;
                sort?: "first_seen_at" | "last_seen_at" | "title" | "company" | "status" | "cluster" | "anzsco_score" | "fit_score" | "jev_decision" | "lane" | "search_mode" | "applied_at" | "tier";
                order?: "asc" | "desc";
                limit?: number;
                offset?: number;
                status?: string[];
                board?: string[];
                lane?: string[];
                category?: string[];
                decision?: string[];
                q?: string | null;
                fs?: ("yes" | "no" | "unknown") | null;
                min_anzsco?: number | null;
                max_anzsco?: number | null;
                min_fit?: number | null;
                max_fit?: number | null;
                days?: number | null;
                locked?: boolean | null;
                tier?: ("top" | "highlight" | "review" | "below")[];
                flag?: ("near_threshold" | "fs_disagree" | "contradiction")[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jobs_v2_api_jobs_v2_get: {
        parameters: {
            query?: {
                sort?: "first_seen_at" | "last_seen_at" | "title" | "company" | "status" | "cluster" | "anzsco_score" | "fit_score" | "jev_decision" | "lane" | "search_mode" | "applied_at" | "tier";
                order?: "asc" | "desc";
                limit?: number;
                offset?: number;
                status?: string[];
                board?: string[];
                lane?: string[];
                category?: string[];
                decision?: string[];
                q?: string | null;
                fs?: ("yes" | "no" | "unknown") | null;
                min_anzsco?: number | null;
                max_anzsco?: number | null;
                min_fit?: number | null;
                max_fit?: number | null;
                days?: number | null;
                locked?: boolean | null;
                tier?: ("top" | "highlight" | "review" | "below")[];
                flag?: ("near_threshold" | "fs_disagree" | "contradiction")[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobPage"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_api_job_get: {
        parameters: {
            query: {
                base_url: string;
                ref_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobDetail"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_filtered_api_export_csv_get: {
        parameters: {
            query?: {
                sort?: "first_seen_at" | "last_seen_at" | "title" | "company" | "status" | "cluster" | "anzsco_score" | "fit_score" | "jev_decision" | "lane" | "search_mode" | "applied_at" | "tier";
                order?: "asc" | "desc";
                status?: string[];
                board?: string[];
                lane?: string[];
                category?: string[];
                decision?: string[];
                q?: string | null;
                fs?: ("yes" | "no" | "unknown") | null;
                min_anzsco?: number | null;
                max_anzsco?: number | null;
                min_fit?: number | null;
                max_fit?: number | null;
                days?: number | null;
                locked?: boolean | null;
                tier?: ("top" | "highlight" | "review" | "below")[];
                flag?: ("near_threshold" | "fs_disagree" | "contradiction")[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_selected_api_export_csv_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    analytics_api_analytics_get: {
        parameters: {
            query?: {
                status?: string[];
                board?: string[];
                lane?: string[];
                days?: number | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Analytics"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_status_api_status_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StatusBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_desk_status_api_apply_desk_get: {
        parameters: {
            query: {
                base_url: string;
                ref_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeskStatus"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_desk_sync_api_apply_desk_sync_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    apply_desk_enqueue_api_apply_desk_queue_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeskQueueBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeskStatus"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_desk_dequeue_api_apply_desk_queue_delete: {
        parameters: {
            query: {
                base_url: string;
                ref_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeskStatus"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_follow_up_api_follow_up_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FollowUpBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_status_bulk_api_status_bulk_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BulkStatusBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BulkStatusResult"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    intake_api_intake_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IntakeBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IntakeResult"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    promote_no_reply_api_maintenance_promote_no_reply_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromoteResult"];
                };
            };
        };
    };
    runs_api_runs_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
                q?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunOut"][];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_run_api_runs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunStartBody"];
            };
        };
        responses: {
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunStarted"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    health_checks_api_health_checks_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunHealth"];
                };
            };
        };
    };
    pack_preview_api_runs_pack_preview_get: {
        parameters: {
            query?: {
                statuses?: string[] | null;
                max_jobs?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PackPreview"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    runs_live_api_runs_live_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunOut"] | null;
                };
            };
        };
    };
    run_status_api_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunOut"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_checks_api_runs__run_id__checks_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunHealth"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_log_api_runs__run_id__log_get: {
        parameters: {
            query?: {
                source?: string;
                lines?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LogTail"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_events_api_runs__run_id__events_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunEvents"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_log_full_api_runs__run_id__log_full_get: {
        parameters: {
            query?: {
                download?: boolean;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": unknown;
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    integrity_api_integrity_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Integrity"];
                };
            };
        };
    };
    resume_run_api_runs__run_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunStarted"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    auto_score_api_auto_score_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    scoring_api_scoring_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScoringOverview"];
                };
            };
        };
    };
    import_fit_csv_api_import_fit_csv_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_import_fit_csv_api_import_fit_csv_post"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImportResult"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_scores_json_api_import_scores_json_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScoresImportBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScoresImportResult"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jev_call_list_api_jev_calls_get: {
        parameters: {
            query?: {
                run_id?: string | null;
                ref_id?: string | null;
                base_url?: string | null;
                kind?: ("ad" | "fit" | "canary")[];
                decision?: ("accept" | "reject" | "unknown")[];
                tier?: ("top" | "highlight" | "review" | "below")[];
                error?: ("any" | "none" | "auth" | "rate_limit" | "timeout" | "schema" | "other") | null;
                since?: string | null;
                until?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JevCallPage"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jev_call_runs_api_jev_runs_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JevRunCalls"][];
                };
            };
        };
    };
    jev_call_detail_api_jev_calls__call_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                call_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JevCallDetail"];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jev_job_calls_api_jev_job_calls_get: {
        parameters: {
            query: {
                ref_id: string;
                base_url?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JevCall"][];
                };
            };
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
