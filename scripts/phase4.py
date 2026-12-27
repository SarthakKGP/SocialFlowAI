"""Local Phase 4 approvals and separately authorized worker processes."""

import argparse
import logging
import time

import httpx
import psycopg

from backend import autonomous,publishing
from backend.config import ConfigError,MetaSettings,database_url,env_reader
from backend.conversation_ai import AISettings,GeminiProvider
from backend.diagnostics import emit
from backend.events import numeric_id
from backend.meta import MetaClient
from backend.repository import Repository


def bounded(low,high):
    def parse(value):
        number=int(value)
        if not low<=number<=high:
            raise argparse.ArgumentTypeError(f"Choose a value from {low} to {high}")
        return number
    return parse


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    m=sub.add_parser("approve-publish")
    m.add_argument("--job",type=int,required=True)
    m.add_argument("--digest",required=True)
    m.add_argument("--approved",action="store_true",required=True)
    m.add_argument("--story-eligible",action="store_true")
    m=sub.add_parser("arm-demo")
    m.add_argument("--customer",action="append",required=True)
    m.add_argument("--media",action="append",default=[])
    m.add_argument("--minutes",type=bounded(1,15),default=10)
    m.add_argument("--outbound-budget",type=bounded(1,10),default=2)
    m.add_argument("--inference-budget",type=bounded(1,10),default=2)
    m.add_argument("--approved",action="store_true",required=True)
    sub.add_parser("cancel-demo")
    for command in ("publisher-worker","demo-worker"):
        m=sub.add_parser(command)
        m.add_argument("--allow-meta",action="store_true")
        m.add_argument("--once",action="store_true")
        m.add_argument("--interval",type=bounded(2,60),default=3)
        if command=="demo-worker":
            m.add_argument("--allow-gemini",action="store_true")
        else:
            m.add_argument("--status-interval",type=bounded(60,120),default=60)
            m.add_argument("--request-limit",type=bounded(3,7),default=7)
            m.add_argument("--requests-per-minute",type=bounded(1,10),default=5)
    args=parser.parse_args()
    read=env_reader()
    account=numeric_id(read("INSTAGRAM_ACCOUNT_ID"))
    for name in ("httpx","httpcore","httpx2","httpcore2","google.genai"):
        logging.getLogger(name).setLevel(logging.CRITICAL+1)
    try:
        if not account:
            raise ConfigError("Configure the authorized Instagram account")
        repo=Repository(database_url())
        if args.command=="approve-publish":
            ok=publishing.approve_job(repo,account,args.job,args.digest,stories=args.story_eligible)
            emit("publishing_approval",approved=ok,job_id=args.job)
            return 0 if ok else 1
        if args.command=="arm-demo":
            customers=sorted(set(args.customer))
            media=sorted(set(args.media))
            if (len(customers)>5 or len(media)>5 or account in customers or any(not numeric_id(x) for x in customers+media)):
                raise ConfigError("Provide up to five explicit valid tester IDs and media IDs")
            scope=autonomous.arm(repo,account,customers,media,args.minutes,args.outbound_budget,args.inference_budget)
            emit("autonomous_approval",armed=scope is not None,**({k:str(v) for k,v in scope.items()} if scope else {}))
            return 0 if scope else 1
        if args.command=="cancel-demo":
            emit("autonomous_cancel",cancelled=autonomous.cancel(repo,account))
            return 0
        if not args.allow_meta:
            emit("external_dispatch_disabled",worker=args.command)
            return 0
        settings=MetaSettings.load()
        if settings.account_id!=account:
            raise ConfigError("Configured account mismatch")
        if args.command=="demo-worker":
            ai=AISettings.load()
            if not args.allow_gemini or ai.provider!="gemini":
                raise ConfigError("Demonstration worker requires separately approved Gemini use")
            provider=GeminiProvider(ai)
        else:
            media=publishing.media_config()
            if not media:
                raise ConfigError("Configure the approved HTTPS media origin and its signing secret")
        with httpx.Client(trust_env=False,transport=httpx.HTTPTransport(retries=0)) as transport:
            client=MetaClient(settings,transport)
            while True:
                outcome=(autonomous.cycle(repo,client,ai,provider) if args.command=="demo-worker" else
                         publishing.cycle(repo,client,*media,poll_seconds=args.status_interval,request_limit=args.request_limit,
                                          minute_limit=args.requests_per_minute))
                if outcome:
                    emit("phase4_worker",worker=args.command,outcome=outcome)
                if args.once:
                    return 0
                time.sleep(args.interval)
    except ConfigError as error:
        emit("configuration_error",reason=str(error))
    except psycopg.Error:
        emit("database_error")
    except KeyboardInterrupt:
        return 130
    return 1


if __name__=="__main__":
    raise SystemExit(main())
