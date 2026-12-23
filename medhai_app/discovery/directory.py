"""
Built-in list of employers whose careers pages publish a public job feed.

Every entry was checked against the live feed (December 2026). Searching them needs no
API key: these are the same public feeds the companies' own careers pages load.
Companies change careers systems now and then; a dead entry just shows up as one
failed source in the Source report and never stops the search.

Format: (display name, spec). The spec is `ats:slug`, or a Workday careers URL.
"""

from __future__ import annotations

import re

from medhai_app.discovery.companies import Board, parse_board_spec

_GREENHOUSE = """
Stripe=stripe; Airbnb=airbnb; Robinhood=robinhood; Datadog=datadog; Coinbase=coinbase; Cloudflare=cloudflare;
MongoDB=mongodb; Elastic=elastic; GitLab=gitlab; Twilio=twilio; Okta=okta; Dropbox=dropbox; Pinterest=pinterest;
Lyft=lyft; Instacart=instacart; Reddit=reddit; Discord=discord; Figma=figma; Databricks=databricks; Brex=brex;
Gusto=gusto; Affirm=affirm; Chime=chime; Squarespace=squarespace; Samsara=samsara; Asana=asana; Airtable=airtable;
Roblox=roblox; Toast=toast; Peloton=peloton; SoFi=sofi; Anthropic=anthropic; Scale AI=scaleai; Verkada=verkada;
Flexport=flexport; Faire=faire; Gemini=gemini; Ripple=ripple; New Relic=newrelic; PagerDuty=pagerduty;
Sumo Logic=sumologic; Cockroach Labs=cockroachlabs; Fivetran=fivetran; Mixpanel=mixpanel; Braze=braze;
LaunchDarkly=launchdarkly; Vercel=vercel; Netlify=netlify; Grafana Labs=grafanalabs; Harness=harnessinc;
JFrog=jfrog; Tanium=tanium; Axon=axon; Anduril=andurilindustries; SpaceX=spacex; Relativity=relativity;
Nuro=nuro; Waymo=waymo; Lucid Motors=lucidmotors; DoorDash=doordashusa; Block=block; Carvana=carvana; Yext=yext;
Appian=appian; Blend=blend; Calendly=calendly; Carta=carta; Checkr=checkr; Dataiku=dataiku;
Doximity=doximity; Duolingo=duolingo; Epic Games=epicgames; Esri=esri; Fastly=fastly; Honeycomb=honeycomb;
IMC Trading=imc; Intercom=intercom; Jane Street=janestreet; Justworks=justworks; Klaviyo=klaviyo; Lattice=lattice;
Mercury=mercury; Monzo=monzo; Nextdoor=nextdoor; Oscar Health=oscar; PathAI=pathai; Qualtrics=qualtrics;
Riskified=riskified; Rubrik=rubrik; Salesloft=salesloft; Sigma Computing=sigmacomputing; Smartsheet=smartsheet;
Taskrabbit=taskrabbit; Tripadvisor=tripadvisor; Twitch=twitch; Upstart=upstart; Watershed=watershed;
Zscaler=zscaler; ZoomInfo=zoominfo; Zocdoc=zocdoc; Betterment=betterment; BitGo=bitgo; Blockchain.com=blockchain;
EarnIn=earnin; Honor=honor; Mozilla=mozilla; Neuralink=neuralink; Pagaya=pagaya; Qventus=qventus; SeatGeek=seatgeek;
StackAdapt=stackadapt; SumUp=sumup; The Trade Desk=thetradedesk; Tubi=tubi; Via=via; Point72=point72;
Akuna Capital=akunacapital; Jump Trading=jumptrading; Virtu Financial=virtu; ZipRecruiter=ziprecruiter;
TCS=tcs; Sigmoid=sigmoid
"""

_LEVER = """
Palantir=palantir; Spotify=spotify; Wealthfront=wealthfront; Binance=binance; Outreach=outreach; Zoox=zoox;
Arcadia=arcadia; Ethena=ethena; Greenlight=greenlight; Hive=hive; Match Group=matchgroup; Nium=nium;
Octopus Energy=octoenergy; Pattern=pattern; PointClickCare=pointclickcare; Rover=rover; Tala=tala; Toptal=toptal;
Zeta Global=zeta; JumpCloud=jumpcloud
"""

_ASHBY = """
OpenAI=openai; Notion=notion; Linear=linear; Perplexity=perplexity; Snowflake=snowflake; Replit=replit;
Vanta=vanta; Sentry=sentry; Airbyte=airbyte; Supabase=supabase; PostHog=posthog; ClickHouse=clickhouse;
Cohere=cohere; ElevenLabs=elevenlabs; Modal=modal; Harvey=harvey; Plaid=plaid; Baseten=baseten;
Character.AI=character; Decagon=decagon; Writer=writer; Sierra=sierra; Cartesia=cartesia; Hightouch=hightouch;
Multiverse=multiverse; Pinecone=pinecone; Weaviate=weaviate; Suno=suno; LangChain=langchain; Lovable=lovable;
Mintlify=mintlify; Warp=warp; Zip=zip; Thoughtworks=thoughtworks
"""

_SMARTRECRUITERS = """
ServiceNow=ServiceNow; Bosch=BoschGroup; Experian=Experian; NielsenIQ=NielsenIQ; Ubisoft=Ubisoft2;
Equinox=Equinox; AbbVie=AbbVie; Canva=Canva; Endava=Endava; Iris Software=IrisSoftware;
Mastech Digital=mastechdigital
"""

# name = tenant wdN site
_WORKDAY = """
Capital One=capitalone wd12 Capital_One; NVIDIA=nvidia wd5 NVIDIAExternalCareerSite;
Salesforce=salesforce wd12 External_Career_Site; Mastercard=mastercard wd1 CorporateCareers;
Adobe=adobe wd5 external_experienced; Intel=intel wd1 External; Target=target wd5 targetcareers;
Fidelity Investments=fmr wd1 FidelityCareers; Bank of America=ghr wd1 Lateral-US; Citi=citi wd5 2;
State Street=statestreet wd1 Global; Travelers=travelers wd5 External; Disney=disney wd5 disneycareer;
Boeing=boeing wd1 EXTERNAL_CAREERS; HP=hp wd5 ExternalCareerSite; Workday=workday wd5 Workday;
CrowdStrike=crowdstrike wd5 crowdstrikecareers; PayPal=paypal wd1 jobs; T-Mobile=tmobile wd1 External;
Humana=humana wd5 Humana_External_Career_Site; CVS Health=cvshealth wd1 CVS_Health_Careers;
Cigna=cigna wd5 cignacareers; Elevance Health=elevancehealth wd1 ANT;
Northrop Grumman=ngc wd1 Northrop_Grumman_External_Site; Accenture=accenture wd103 AccentureCareers;
Equifax=equifax wd5 External; Verizon=verizon wd12 verizon-careers; General Motors=generalmotors wd5 Careers_GM;
Zillow=zillow wd5 Zillow_Group_External; Red Hat=redhat wd5 jobs; Motorola Solutions=motorolasolutions wd5 Careers;
Autodesk=autodesk wd1 Ext; Cadence=cadence wd1 External_Careers; Broadcom=broadcom wd1 External_Career;
U.S. Bank=usbank wd1 US_Bank_Careers; PNC=pnc wd5 External; Truist=truist wd1 Careers;
Morgan Stanley=ms wd5 External; BlackRock=blackrock wd1 BlackRock_Professional;
Nasdaq=nasdaq wd1 Global_External_Site; S&P Global=spgi wd5 SPGI_Careers; Fiserv=fiserv wd5 EXT;
GEICO=geico wd1 External; Allstate=allstate wd5 allstate_careers; Nationwide=nationwide wd1 Nationwide_Career;
USAA=usaa wd1 USAAJOBSWD; Unum=unum wd1 External; Centene=centene wd5 Centene_External;
Lowe's=lowes wd5 LWS_External_CS; The Home Depot=homedepot wd5 CareerDepot; Nike=nike wd1 nke;
Procter & Gamble=pg wd5 1000; Pfizer=pfizer wd1 PfizerCareers; Abbott=abbott wd5 abbottcareers;
Medtronic=medtronic wd1 MedtronicCareers; 3M=3m wd1 Search; Leidos=leidos wd5 External;
Booz Allen Hamilton=bah wd1 BAH_Jobs; CACI=caci wd1 External; AT&T=att wd1 ATTGeneral;
Cisco=cisco wd5 Cisco_Careers; eBay=ebay wd5 apply; Warner Bros. Discovery=warnerbros wd5 global;
Fox=fox wd1 Domestic; Micron=micron wd1 External; Analog Devices=analogdevices wd1 External;
Marvell=marvell wd1 MarvellCareers; KLA=kla wd1 Search; Cardinal Health=cardinalhealth wd1 EXT;
Carrier=carrier wd5 jobs; Rockwell Automation=rockwellautomation wd1 External_Rockwell_Automation;
Thomson Reuters=thomsonreuters wd5 External_Career_Site; RELX=relx wd3 RELX; Gartner=gartner wd5 EXT;
CDK Global=cdk wd1 CDK; Broadridge=broadridge wd5 Careers; SS&C Technologies=ssctech wd1 SSCTechnologies;
CME Group=cmegroup wd1 cme_careers; Cboe=cboe wd1 External_Career_CBOE; RBC=rbc wd3 RBCGLOBAL1;
BMO=bmo wd3 External; Deutsche Bank=db wd3 DBWebSite; Santander=santander wd3 SantanderCareers;
Wells Fargo=wf wd1 WellsFargoJobs; Unisys=unisys wd5 External; Walmart=walmart wd504 WalmartExternal;
Comcast=comcast wd115 Comcast_Careers; Visa=visa wd5 Visa; Fannie Mae=fanniemae wd1 FannieMaeCareers;
Freddie Mac=freddiemac wd5 External; Toyota=toyota wd503 TMNA; Empower=empower wd12 empower;
American Family Insurance=amfam wd1 Careers; Kemper=kemper wd5 Kemper_Careers;
The Hartford=thehartford wd5 Careers_External; Synechron=synechron wd1 SynechronCareers;
Guidehouse=guidehouse wd1 External; Genpact=genpact wd108 External_Careers; Eli Lilly=lilly wd115 LLY;
Highmark Health=highmarkhealth wd1 highmark; Sysco=sysco wd5 syscocareers; Equinix=equinix wd1 External;
Kohl's=kohls wd504 kohlscareers; Nordstrom=nordstrom wd501 nordstrom_careers; McKesson=mckesson wd3 External_Careers;
Vanguard=vanguard wd5 vanguard_external; Cox=cox wd1 Cox_External_Career_Site_1; Gap Inc.=gapinc wd1 GAPINC;
AIG=aig wd1 aig; TIAA=tiaa wd1 Search; Ameriprise=ameriprise wd5 Ameriprise; Regions Bank=regions wd5 Regions_Careers;
KeyBank=keybank wd5 External_Career_Site; Huntington Bank=huntington wd12 HNBcareers; M&T Bank=mtb wd5 MTB;
FIS=fis wd5 SearchJobs; TransUnion=transunion wd5 TransUnion; Expedia=expedia wd108 search;
Chewy=chewy wd5 External; GDIT=gdit wd5 External_Career_Site; Johnson & Johnson=jj wd5 JJ;
Amgen=amgen wd1 Careers; Labcorp=labcorp wd1 External; HCSC=hcsc wd1 HCSC_External;
DXC Technology=dxctechnology wd1 DXCJobs; NCR=ncr wd1 ext_us; Guidewire=guidewire wd5 external; Zoom=zoom wd5 Zoom;
GE HealthCare=gehc wd5 GEHC_ExternalSite; GE Aerospace=geaerospace wd5 GE_ExternalSite;
Stryker=stryker wd1 StrykerCareers; athenahealth=athenahealth wd1 External; Crowe=crowe wd12 External_Careers;
PwC=pwc wd3 Global_Experienced_Careers; Genesys=genesys wd1 Genesys; Sabre=sabre wd1 SabreJobs;
FactSet=factset wd108 FactSetCareers; Raymond James=raymondjames wd1 RaymondJamesCareers;
T. Rowe Price=troweprice wd5 TRowePrice; Invesco=invesco wd1 IVZ; Northern Trust=ntrs wd1 northerntrust;
TD Bank=td wd3 TD_Bank_Careers; Barclays=barclays wd3 External_Career_Site_Barclays; MUFG=mufgub wd3 MUFG-Careers;
CSAA Insurance=aaaie wd1 CSAACareers; EverCommerce=evercommerce wd1 EverCommerce_Careers
"""

# name = host site
_ORACLE = """
JPMorgan Chase=jpmc.fa.oraclecloud.com CX_1001; Goldman Sachs=hdpc.fa.us2.oraclecloud.com LateralHiring;
American Express=egug.fa.us2.oraclecloud.com CX_1; BNY=eofe.fa.us2.oraclecloud.com CX_1001;
Oracle=eeho.fa.us2.oraclecloud.com CX_45001; DTCC=ebxr.fa.us2.oraclecloud.com CX_1;
Ford=efds.fa.em5.oraclecloud.com CX_1; Honeywell=ibqbjb.fa.ocs.oraclecloud.com CX_1;
Hexaware=fa-etqo-saasfaprod1.fa.ocs.oraclecloud.com CX_1; Chubb=fa-ewgu-saasfaprod1.fa.ocs.oraclecloud.com CX_1;
Nokia=fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com CX_1
"""

_AMAZON = "Amazon=amazon"


def _parse(block: str, ats: str) -> list[tuple[str, str]]:
    out = []
    for item in block.replace("\n", " ").split(";"):
        if "=" not in item:
            continue
        name, value = (s.strip() for s in item.split("=", 1))
        if ats == "workday":
            tenant, wd, site = value.split()
            out.append((name, f"https://{tenant}.{wd}.myworkdayjobs.com/{site}"))
        elif ats == "oracle":
            host, site = value.split()
            out.append((name, f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"))
        else:
            out.append((name, f"{ats}:{value}"))
    return out


DIRECTORY: list[tuple[str, str]] = (
    _parse(_GREENHOUSE, "greenhouse")
    + _parse(_LEVER, "lever")
    + _parse(_ASHBY, "ashby")
    + _parse(_SMARTRECRUITERS, "smartrecruiters")
    + _parse(_WORKDAY, "workday")
    + _parse(_ORACLE, "oracle")
    + _parse(_AMAZON, "amazon")
)


def directory_boards() -> list[Board]:
    """Every built-in employer as a Board carrying its display name."""
    boards = []
    for name, spec in DIRECTORY:
        b = parse_board_spec(spec)
        if isinstance(b, Board):
            boards.append(Board(b.ats, b.slug, b.host, b.site, name=name))
    return boards


def directory_board(name: str) -> Board | None:
    """A built-in employer by display name, so typing 'Capital One' works although it uses Workday."""
    key = re.sub(r"[^a-z0-9]+", "", (name or "").lower())
    return next((b for b in directory_boards() if re.sub(r"[^a-z0-9]+", "", b.name.lower()) == key), None) if key else None


def directory_summary() -> str:
    """Human-readable list, grouped by careers system, for the 'View list' dialog."""
    groups: dict[str, list[str]] = {}
    for b in directory_boards():
        groups.setdefault(b.ats, []).append(b.name)
    lines = [f"{len(DIRECTORY)} employers with public careers feeds (no key needed).\n"]
    labels = {"workday": "Workday (large enterprises)", "greenhouse": "Greenhouse", "lever": "Lever",
              "ashby": "Ashby", "smartrecruiters": "SmartRecruiters",
              "oracle": "Oracle Cloud (large enterprises)", "amazon": "Amazon"}
    for ats in ("workday", "oracle", "amazon", "greenhouse", "ashby", "lever", "smartrecruiters"):
        names = sorted(groups.get(ats, []), key=str.lower)
        if names:
            lines.append(f"{labels[ats]} ({len(names)}):")
            lines.append("  " + ", ".join(names) + "\n")
    lines.append("Want a company that isn't here? Add its name or careers-page URL under "
                 "'Company career pages'.")
    return "\n".join(lines)
