"""CreativePort adapter, in-process (ADR-0018 §2): each method calls the function it is named after.

Generated: python tools/arch/gen_port.py creative Creative services.creative.engine:default_engine:engine_default_engine services.creative.engine:record:engine_record services.creative.engine:resolve:engine_resolve services.creative.engine:job_plan:engine_job_plan services.creative.engine:save_job_plan:engine_save_job_plan services.creative.engine:check_plan:engine_check_plan services.creative.local_agent:apply_character:local_apply_character services.creative.local_agent:build_prompt:local_build_prompt services.creative.local_agent:complete:local_complete services.creative.local_agent:fill_subtitles:local_fill_subtitles services.creative.local_agent:fit_start:local_fit_start services.creative.local_agent:fit_next:local_fit_next services.creative.local_agent:fit_take:local_fit_take services.creative.local_agent:qa_hints:local_qa_hints services.creative.local_agent:scene_plan_issues:local_scene_plan_issues services.creative.local_agent:write_outputs:local_write_outputs services.creative.series:prompt_block:series_prompt_block services.creative.series:script_issues:series_script_issues services.creative.series:approve:series_approve services.creative.series:check_music:series_check_music services.creative.series:check_settings:series_check_settings services.creative.series:create:series_create services.creative.series:episode_research:series_episode_research services.creative.series:list_all:series_list_all services.creative.series:plan_engine:series_plan_engine services.creative.series:save:series_save services.creative.series:set_state:series_set_state services.creative.series:tokens_used:series_tokens_used services.creative.series:write_episode:series_write_episode services.creative.series:replan_blocker:series_replan_blocker services.creative.series:restore_episode_research:series_restore_episode_research services.creative.series:caption_issues:series_caption_issues services.creative.story:stage_spec:story_stage_spec services.creative.story:brief_patch:story_brief_patch services.creative.story:scene_image:story_scene_image services.creative.usage:record:usage_record services.creative.series_plan:plan:series_plan services.creative.engine:detected_engine:engine_detected_engine services.creative.engine:read:engine_read services.creative.lab:try_stage:lab_try_stage services.creative.local_agent:agent_dir:local_agent_dir services.creative.local_agent:agent_get:local_agent_get services.creative.local_agent:ai_image_min:local_ai_image_min services.creative.local_agent:available:local_available services.creative.model_fit:classify:model_fit_classify services.creative.outline_file:extract:outline_file_extract services.creative.series:advice_rev:series_advice_rev services.creative.series:edit_plan:series_edit_plan services.creative.series:link_warnings:series_link_warnings services.creative.series:music_label:series_music_label services.creative.series:pool:series_pool services.creative.series:set_mode:series_set_mode services.creative.series:set_outline:series_set_outline services.creative.series_plan:agent_prompt:series_plan_agent_prompt services.creative.series_plan:chat_prompt:series_plan_chat_prompt services.creative.series_plan:submit:series_plan_submit services.creative.stage_cli:approve:stage_cli_approve services.creative.usage:from_agent_log:usage_from_agent_log services.creative.usage:summary:usage_summary services.creative.stage_cli:approve_message:stage_cli_approve_message services.creative.series:cast_check:series_cast_check services.creative.claude_api:complete:claude_api_complete services.creative.claude_api:status:claude_api_status services.creative.claude_api:save_settings:claude_api_save_settings services.creative.series:outline_issues:series_outline_issues services.creative.chapters:count:chapters_count services.creative.chapters:prompt:chapters_prompt services.creative.chapters:parse:chapters_parse services.creative.chapters:answer:chapters_answer services.creative.chapters:cached:chapters_cached services.creative.chapters:keep:chapters_keep services.creative.chapters:forget:chapters_forget services.creative.chapters:attempt:chapters_attempt services.creative.chapters:resumed_issues:chapters_resumed_issues services.creative.model_quota:active:model_quota_active
Module attributes are looked up at call time, so a test that patches the function still applies.
engine.using / current are not here since ADR-0027: callers use libs.contracts.engines (a contextvar of their process)."""

from __future__ import annotations

from services.creative import engine as _engine
from services.creative import local_agent as _local_agent
from services.creative import series as _series
from services.creative import series_plan as _series_plan
from services.creative import story as _story
from services.creative import usage as _usage
from services.creative import lab as _lab
from services.creative import model_fit as _model_fit
from services.creative import outline_file as _outline_file
from services.creative import stage_cli as _stage_cli
from services.creative import claude_api as _claude_api
from services.creative import chapters as _chapters
from services.creative import model_quota as _model_quota


class CreativeAdapter:
    def engine_default_engine(self, cfg):
        return _engine.default_engine(cfg)

    def engine_record(self, job_id, stage, engine, model=None):
        return _engine.record(job_id, stage, engine, model)

    def engine_resolve(self, job_id, stage, cfg, override=None, base_engine=None):
        return _engine.resolve(job_id, stage, cfg, override, base_engine)

    def engine_job_plan(self, job_id):
        return _engine.job_plan(job_id)

    def engine_save_job_plan(self, job_id, plan):
        return _engine.save_job_plan(job_id, plan)

    def engine_check_plan(self, plan):
        return _engine.check_plan(plan)

    def local_apply_character(self, job):
        return _local_agent.apply_character(job)

    def local_build_prompt(self, job, stage, feedback=None, qa_issues=None, engine='local'):
        return _local_agent.build_prompt(job, stage, feedback, qa_issues, engine)

    def local_complete(self, prompt, timeout_s):
        return _local_agent.complete(prompt, timeout_s)

    def local_fill_subtitles(self, job):
        return _local_agent.fill_subtitles(job)

    def local_fit_start(self, job, rounds=2):
        return _local_agent.fit_start(job, rounds)

    def local_fit_next(self, job, st):
        return _local_agent.fit_next(job, st)

    def local_fit_take(self, job, st, ok, text):
        return _local_agent.fit_take(job, st, ok, text)

    def local_qa_hints(self, job):
        return _local_agent.qa_hints(job)

    def local_scene_plan_issues(self, job):
        return _local_agent.scene_plan_issues(job)

    def local_write_outputs(self, job, stage, answer):
        return _local_agent.write_outputs(job, stage, answer)

    def series_prompt_block(self, job, stage):
        return _series.prompt_block(job, stage)

    def series_script_issues(self, job, script=None):
        return _series.script_issues(job, script)

    def series_approve(self, sid, by='chủ studio (UI)'):
        return _series.approve(sid, by)

    def series_check_music(self, value):
        return _series.check_music(value)

    def series_check_settings(self, s):
        return _series.check_settings(s)

    def series_create(self, theme, settings, outline=None):
        return _series.create(theme, settings, outline)

    def series_episode_research(self, data, ep):
        return _series.episode_research(data, ep)

    def series_list_all(self):
        return _series.list_all()

    def series_plan_engine(self, settings, cfg):
        return _series.plan_engine(settings, cfg)

    def series_save(self, data):
        return _series.save(data)

    def series_set_state(self, sid, state, **extra):
        return _series.set_state(sid, state, **extra)

    def series_tokens_used(self, sid, job_usage):
        return _series.tokens_used(sid, job_usage)

    def series_write_episode(self, job, data, ep):
        return _series.write_episode(job, data, ep)

    def series_replan_blocker(self, data):
        return _series.replan_blocker(data)

    def series_restore_episode_research(self, job):
        return _series.restore_episode_research(job)

    def series_caption_issues(self, job, title_line, tagsets):
        return _series.caption_issues(job, title_line, tagsets)

    def story_stage_spec(self, job, spec):
        return _story.stage_spec(job, spec)

    def story_brief_patch(self, data, brief):
        return _story.brief_patch(data, brief)

    def story_scene_image(self, job, prompt):
        return _story.scene_image(job, prompt)

    def usage_record(self, job, stage, engine, model, usage=None, elapsed_s=None, ok=True, cost_usd=None):
        return _usage.record(job, stage, engine, model, usage, elapsed_s, ok, cost_usd)

    def series_plan(self, *args, **kwargs):
        return _series_plan.plan(*args, **kwargs)

    def engine_detected_engine(self, cfg):
        return _engine.detected_engine(cfg)

    def engine_read(self, job_id):
        return _engine.read(job_id)

    def lab_try_stage(self, job, stage, model, timeout_s=None):
        return _lab.try_stage(job, stage, model, timeout_s)

    def local_agent_dir(self):
        return _local_agent.agent_dir()

    def local_agent_get(self, path, timeout=5.0):
        return _local_agent.agent_get(path, timeout)

    def local_ai_image_min(self):
        return _local_agent.ai_image_min()

    def local_available(self):
        return _local_agent.available()

    def model_fit_classify(self, model_id, coding_fit=None, label=''):
        return _model_fit.classify(model_id, coding_fit, label)

    def outline_file_extract(self, name, data):
        return _outline_file.extract(name, data)

    def series_advice_rev(self, data):
        return _series.advice_rev(data)

    def series_edit_plan(self, sid, title, hashtag, episodes):
        return _series.edit_plan(sid, title, hashtag, episodes)

    def series_link_warnings(self, sid):
        return _series.link_warnings(sid)

    def series_music_label(self, settings, default_source='ai'):
        return _series.music_label(settings, default_source)

    def series_pool(self, sid):
        return _series.pool(sid)

    def series_set_mode(self, sid, mode, by='chủ studio (UI)'):
        return _series.set_mode(sid, mode, by)

    def series_set_outline(self, sid, outline):
        return _series.set_outline(sid, outline)

    def series_plan_agent_prompt(self, sid):
        return _series_plan.agent_prompt(sid)

    def series_plan_chat_prompt(self, sid):
        return _series_plan.chat_prompt(sid)

    def series_plan_submit(self, sid, text, by='agent chat', budget_s=None):
        return _series_plan.submit(sid, text, by, budget_s)

    def stage_cli_approve(self, job, stage=None, angle=None, via='CLI'):
        return _stage_cli.approve(job, stage, angle, via)

    def usage_from_agent_log(self, lines):
        return _usage.from_agent_log(lines)

    def usage_summary(self, job, fallback=None):
        return _usage.summary(job, fallback)

    def stage_cli_approve_message(self, cmd):
        return _stage_cli.approve_message(cmd)

    def series_cast_check(self, cast, language='vi'):
        return _series.cast_check(cast, language)

    def claude_api_complete(self, prompt, timeout_s):
        return _claude_api.complete(prompt, timeout_s)

    def claude_api_status(self):
        return _claude_api.status()

    def claude_api_save_settings(self, enabled, daily_budget_usd, monthly_budget_usd, by):
        return _claude_api.save_settings(enabled, daily_budget_usd, monthly_budget_usd, by)

    def series_outline_issues(self, job):
        return _series.outline_issues(job)

    def chapters_count(self, job):
        return _chapters.count(job)

    def chapters_prompt(self, job, spec, i, parts, feedback=None, issues=None, engine='local'):
        return _chapters.prompt(job, spec, i, parts, feedback, issues, engine)

    def chapters_parse(self, job, spec, text):
        return _chapters.parse(job, spec, text)

    def chapters_answer(self, job, parts):
        return _chapters.answer(job, parts)

    def chapters_cached(self, job, prompt_text):
        return _chapters.cached(job, prompt_text)

    def chapters_keep(self, job, prompt_text, part):
        return _chapters.keep(job, prompt_text, part)

    def chapters_forget(self, job):
        return _chapters.forget(job)

    def chapters_attempt(self, job, feedback, issues):
        return _chapters.attempt(job, feedback, issues)

    def chapters_resumed_issues(self, job, feedback):
        return _chapters.resumed_issues(job, feedback)

    def model_quota_active(self):
        return _model_quota.active()
