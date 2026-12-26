"""Local Phase 2 draft worker and explicitly approved one-DM test commands."""

import argparse
import logging
import time

import httpx
import psycopg

from backend.config import ConfigError, MetaSettings, database_url, env_reader
from backend.conversation_ai import AISettings, GeminiProvider, MockProvider
from backend.conversation_dispatch import arm_dm, send_dm
from backend.conversations import process_turn
from backend.diagnostics import emit
from backend.events import numeric_id
from backend.meta import MetaClient
from backend.repository import Repository


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    worker=sub.add_parser("worker")
    worker.add_argument("--once",action="store_true")
    worker.add_argument("--approve-gemini",action="store_true")
    for name in ("arm-dm","send-dm"):
        command=sub.add_parser(name)
        command.add_argument("--event",type=int,required=True)
        command.add_argument("--approved",action="store_true")
    args=parser.parse_args()
    try:
        read=env_reader()
        account=numeric_id(read("INSTAGRAM_ACCOUNT_ID"))
        customer=numeric_id(read("INSTAGRAM_TEST_CUSTOMER_ID"))
        if not account:
            raise ConfigError("Set INSTAGRAM_ACCOUNT_ID.")
        repo=Repository(database_url())
        for logger in ("httpx","httpcore","httpx2","httpcore2","google.genai"):
            logging.getLogger(logger).setLevel(logging.CRITICAL+1)
        if args.command == "worker":
            settings=AISettings.load()
            if settings.provider=="off":
                raise ConfigError("Set CONVERSATION_AI_PROVIDER to mock for local testing.")
            if settings.provider=="gemini" and (not args.approve_gemini or not customer or customer==account):
                raise ConfigError("Gemini requires explicit approval and a designated test customer.")
            provider=GeminiProvider(settings) if settings.provider=="gemini" else MockProvider()
            while True:
                did_work=process_turn(repo,account,settings,provider,
                                      customer=customer if settings.provider=="gemini" else None)
                if args.once:
                    emit("conversation_worker_cycle",processed=did_work)
                    return 0
                if not did_work:
                    time.sleep(1)
        if not args.approved or not customer or customer==account:
            raise ConfigError("This command requires explicit owner approval and a designated test customer.")
        if args.command=="arm-dm":
            result=arm_dm(repo,account,customer,args.event)
        else:
            settings=MetaSettings.load()
            with httpx.Client(trust_env=False,transport=httpx.HTTPTransport(retries=0)) as http:
                result=send_dm(repo,MetaClient(settings,http),account,customer,args.event)
        emit("conversation_dispatch",event_id=args.event,outcome=result)
        return 0 if result in {"armed","sent"} else 1
    except ConfigError as error:
        emit("configuration_error",reason=str(error))
    except psycopg.Error:
        emit("database_error")
    except KeyboardInterrupt:
        return 130
    return 1


if __name__=="__main__":
    raise SystemExit(main())
