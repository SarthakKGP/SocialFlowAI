"""Generate one campaign from a locally reviewed brief after explicit provider approval."""
import argparse
import logging

from backend.config import ConfigError,database_url,env_reader
from backend.conversation_ai import AISettings,ProviderFailure
from backend.diagnostics import emit
from backend.events import numeric_id
from backend.growth import Brief,gemini_campaign
from backend.repository import Repository


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief-campaign",type=int,required=True)
    parser.add_argument("--approved",action="store_true",required=True)
    args=parser.parse_args()
    for name in ("httpx","httpcore","httpx2","httpcore2","google.genai"):
        logging.getLogger(name).setLevel(logging.CRITICAL+1)
    try:
        settings=AISettings.load()
        account=numeric_id(env_reader()("INSTAGRAM_ACCOUNT_ID"))
        if not account or settings.provider!="gemini":
            raise ConfigError("Configure the authorized account and enable Gemini for this process")
        repo=Repository(database_url())
        with repo.connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            flags=repo.settings(db)
            if (flags["automation_enabled"] or not flags["dry_run"] or repo.active_test(db)
                    or db.execute("SELECT 1 FROM autonomous_windows WHERE stopped_at IS NULL AND expires_at>now()").fetchone()):
                raise ConfigError("Disarm live automation and enable dry-run before campaign generation")
            row=db.execute("SELECT brief FROM growth_campaigns WHERE account_id=%s AND id=%s",
                           (account,args.brief_campaign)).fetchone()
        if not row:
            raise ConfigError("Campaign brief unavailable")
        result=gemini_campaign(repo,account,Brief.model_validate(row["brief"]),settings)
        emit("growth_campaign_generated",campaign_id=result["id"])
        return 0
    except ProviderFailure as error:
        emit("growth_campaign_failed",reason=str(error))
    except ConfigError as error:
        emit("configuration_error",reason=str(error))
    return 1


if __name__=="__main__":
    raise SystemExit(main())
