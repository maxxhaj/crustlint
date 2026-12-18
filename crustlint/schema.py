"""Crustdata search API rules, transcribed by hand from docs.crustdata.com
(API version 2025-11-01, read on 2026-12-18).

Type codes: s=string, S=string list, i=integer, n=number, d=date/datetime,
b=boolean, g=geo point, o=object (null checks only).
"""

import re

API_VERSION = "2025-11-01"
BASE_URL = "https://api.crustdata.com"

DOCS = {
    "company": "https://docs.crustdata.com/company-docs/search/reference.md",
    "person": "https://docs.crustdata.com/person-docs/search/reference.md",
    "job": "https://docs.crustdata.com/job-docs/search/reference.md",
    "errors": "https://docs.crustdata.com/openapi-specs/2025-11-01/best-practices.md",
}

ALL_OPS = {
    "=", "!=", "<", "=<", ">", "=>", "in", "not_in", "is_null", "is_not_null",
    "(.)", "[.]", "(!)", "contains", "not_contains", "has_all",
    "geo_distance", "geo_exclude", "geo_polygon",
}
TEXT_OPS = {"(.)", "[.]", "(!)", "contains", "not_contains"}
COMPARE_OPS = {"<", "=<", ">", "=>"}
NEGATIVE_OPS = {"!=", "not_in", "(!)", "not_contains", "geo_exclude"}
GEO_OPS = {"geo_distance", "geo_exclude", "geo_polygon"}
NULL_OPS = {"is_null", "is_not_null"}
GEO_UNITS = {"km", "mi", "miles", "m", "meters", "ft", "feet"}

# Wrong spellings people actually type, mapped to the right operator.
OP_FIXES = {">=": "=>", "<=": "=<", "==": "=", "<>": "!=", "eq": "=", "neq": "!=",
            "gte": "=>", "lte": "=<", "gt": ">", "lt": "<", "like": "(.)",
            "ilike": "(.)", "not in": "not_in", "nin": "not_in", "notin": "not_in",
            "isnull": "is_null", "is null": "is_null", "notnull": "is_not_null",
            "is not null": "is_not_null", "exists": "is_not_null"}

_DEPARTMENTS = (
    "accounting administrative arts_and_design business_development "
    "community_and_social_services consulting customer_success_and_support education "
    "engineering entrepreneurship finance healthcare_services human_resources "
    "information_technology legal marketing media_and_communication "
    "military_and_protective_services operations product_management "
    "program_and_project_management purchasing quality_assurance real_estate research "
    "sales support"
).split()


def _expand(prefix, names, t):
    return {f"{prefix}{n}": t for n in names.split()}


# ---------------------------------------------------------------- company
_c = {}
_c.update({"crustdata_company_id": "i", "basic_info.company_id": "i",
           "metadata.growth_calculation_date": "d", "updated_at": "d", "indexed_at": "d"})
_c.update(_expand("basic_info.", "name primary_domain website professional_network_url "
                  "professional_network_id company_type status employee_count_range "
                  "profile_name description", "s"))
_c.update({"basic_info.year_founded": "i", "basic_info.markets": "S",
           "basic_info.industries": "S", "basic_info.all_domains": "S"})
_c.update({"revenue.estimated.lower_bound_usd": "i", "revenue.estimated.upper_bound_usd": "i",
           "revenue.acquisition_status": "s", "revenue.public_markets.ipo_date": "d",
           "revenue.public_markets.fiscal_year_end": "s",
           "revenue.public_markets.stock_symbols": "S",
           "funding.total_investment_usd": "n", "funding.last_round_amount_usd": "n",
           "funding.last_fundraise_date": "d", "funding.last_round_type": "s",
           "funding.investors": "S"})
_c.update({"headcount.total": "i", "headcount.largest_headcount_country": "s"})
for w in ("1m", "3m", "6m", "12m"):
    _c[f"headcount.growth_percent.{w}"] = "n"
    _c[f"headcount.growth_absolute.{w}"] = "i"
for d in _DEPARTMENTS:
    for p in ("distribution", "distribution_percent", "growth_6m", "growth_yoy"):
        _c[f"roles.{p}.{d}"] = "o"
_c.update(_expand("locations.", "country state city headquarters street_address", "s"))
_c["locations.all_office_addresses"] = "S"
_c.update(_expand("maps.locations.", "formatted_address street_address city state state_code "
                  "country country_code postal_code timezone", "s"))
_c["maps.locations.location_geo"] = "g"
_c.update({"taxonomy.professional_network_industry": "S", "taxonomy.categories": "S",
           "taxonomy.professional_network_specialities": "S"})
_c.update(_expand("taxonomy.primary_naics_detail.", "naics_code sector sub_sector "
                  "industry_group industry", "s"))
_c["taxonomy.primary_naics_detail.year"] = "i"
_c.update({"taxonomy.sic_detail_list.sic_code": "S", "taxonomy.sic_detail_list.industry": "S",
           "taxonomy.sic_detail_list.year": "i"})
_c.update({"followers.count": "i", "followers.mom_percent": "n", "followers.qoq_percent": "n",
           "followers.six_months_growth_percent": "n", "followers.yoy_percent": "n"})
_c.update(_expand("social_profiles.", "twitter_url crunchbase.url crunchbase.uuid "
                  "professional_network", "s"))
_c.update({"competitors.company_ids": "S", "competitors.websites": "S",
           "technographics.total_technologies": "i", "technographics.top_technologies": "S",
           "technographics.technologies.name": "S",
           "technographics.technologies.category": "S",
           "technographics.technologies.super_category": "S"})

COMPANY = {
    "endpoint": "/company/search",
    "top_keys": {"filters", "search", "fields", "sorts", "limit", "cursor"},
    "groups": {"and", "all_of"},
    "ops": ALL_OPS,
    "fields": _c,
    "sortable": set("""crustdata_company_id basic_info.company_id metadata.growth_calculation_date
        updated_at indexed_at basic_info.name basic_info.primary_domain basic_info.year_founded
        basic_info.employee_count_range revenue.estimated.lower_bound_usd
        revenue.estimated.upper_bound_usd revenue.public_markets.ipo_date
        funding.total_investment_usd funding.last_round_amount_usd funding.last_fundraise_date
        headcount.total headcount.largest_headcount_country locations.country followers.count
        technographics.total_technologies""".split())
        | {f"headcount.growth_{k}.{w}" for k in ("percent", "absolute")
           for w in ("1m", "3m", "6m", "12m")},
    "has_all_prefixes": ("technographics.technologies.", "taxonomy.sic_detail_list."),
    "geo_fields": {"maps.locations.location_geo"},
    "limit_max": 1000,
    "ranked_limit_max": 100,
}

# ---------------------------------------------------------------- person
_p = {"crustdata_person_id": "i", "metadata.updated_at": "d",
      "metadata.last_scraped_source": "s"}
_p.update(_expand("basic_profile.", "name first_name last_name headline summary location "
                  "location.full_location location.city location.state location.country "
                  "location.continent normalized_title.department "
                  "normalized_title.sub_department normalized_title.matched_title "
                  "professional_network_name", "s"))
_p.update({"basic_profile.languages": "S", "basic_profile.last_updated": "d"})
_p.update(_expand("professional_network.", "location.raw location location.city location.state "
                  "location.country location.continent metadata.last_scraped_source", "s"))
_p.update({"professional_network.connections": "i", "professional_network.followers": "i",
           "professional_network.open_to_cards": "S",
           "skills.professional_network_skills": "S"})
_emp_common = {
    "company_name": "s", "title": "s", "description": "s", "seniority_level": "s",
    "function_category": "s", "start_date": "d", "company_id": "i",
    "professional_network_id": "s", "company_website_domain": "s", "company_domains": "s",
    "company_headcount_latest": "i", "company_headcount_range": "s",
    "company_industries": "S", "company_professional_network_industry": "S",
    "company_type": "s", "company_status": "s", "company_headquarters_country": "s",
    "company_hq_location": "s", "employment_type": "s", "is_default": "b",
    "years_at_company_raw": "n", "business_email_verified": "b",
}
for k, t in {**_emp_common, "end_date": "d", "location": "s", "company_website": "s"}.items():
    _p[f"experience.employment_details.{k}"] = t
for when in ("current", "past"):
    for k, t in {**_emp_common, "name": "s", "position_id": "s",
                 "company_professional_network_profile_url": "s",
                 "company_linkedin_profile_url": "s"}.items():
        _p[f"experience.employment_details.{when}.{k}"] = t
_p.update(_expand("education.schools.", "school degree field_of_study activities_and_societies "
                  "location location.city location.state location.country "
                  "location.continent location.full_location", "s"))
_p.update({"education.schools.start_year": "i", "education.schools.end_year": "i"})
_p.update(_expand("certifications.", "name issuing_organization credential_id credential_url", "s"))
_p.update({"certifications.issue_date": "d", "certifications.expiration_date": "d",
           "honors.title": "s", "social_handles.twitter_handle": "s",
           "contact.has_business_email": "b"})
_p.update(_expand("dev_platform_profiles.", "username profile_url name bio location "
                  "website_url company_text", "s"))
_p["dev_platform_profiles.is_hireable"] = "b"
_p.update(_expand("dev_platform_profiles.", "followers following public_repo_count total_repos "
                  "total_stars max_stars median_stars", "n"))
_p.update({"dev_platform_profiles.metadata.created_at": "d",
           "dev_platform_profiles.all_languages": "S", "dev_platform_profiles.all_topics": "S"})
_p.update(_expand("dev_platform_profiles.repos.", "full_name owner description primary_language "
                  "license_key", "s"))
_p["dev_platform_profiles.repos.topics"] = "S"
_p.update(_expand("dev_platform_profiles.repos.", "is_fork archived disabled is_template "
                  "has_issues has_projects has_wiki", "b"))
_p.update(_expand("dev_platform_profiles.repos.", "stars forks_count open_issues_count size", "n"))
_p.update(_expand("dev_platform_profiles.repos.", "github_created_at github_updated_at "
                  "github_pushed_at", "d"))
_p.update(_expand("research_profiles.", "name designation affiliated_organisation "
                  "verified_email_domain website", "s"))
_p["research_profiles.research_interests"] = "S"
_p.update(_expand("research_profiles.", "article_count co_author_count citations_count.all "
                  "citations_count.recent h_index.all h_index.recent i10_index.all "
                  "i10_index.recent", "n"))
_p.update({"research_profiles.metadata.last_scraped_source": "d",
           "research_profiles.articles.title": "s", "research_profiles.articles.url": "s",
           "research_profiles.articles.publication_year": "s",
           "research_profiles.co_authors.id": "s", "research_profiles.co_authors.name": "s",
           "assessment.authenticity.tier": "i", "assessment.authenticity.verdict": "s",
           "recently_changed_jobs": "b", "years_of_experience_raw": "n",
           "years_of_experience": "s"})

PERSON = {
    "endpoint": "/person/search",
    "top_keys": {"filters", "fields", "sorts", "limit", "count", "cursor", "post_processing",
                 "preview", "return_query", "explain", "search", "mode"},
    "groups": {"and", "or", "all_of"},
    "ops": ALL_OPS - {"contains", "not_contains"},
    "fields": _p,
    "sortable": set("""crustdata_person_id metadata.updated_at basic_profile.name
        basic_profile.location basic_profile.location.city basic_profile.location.state
        basic_profile.location.country basic_profile.location.full_location
        professional_network.connections professional_network.followers
        experience.employment_details.start_date experience.employment_details.company_id
        experience.employment_details.company_headcount_latest
        experience.employment_details.years_at_company_raw recently_changed_jobs
        years_of_experience_raw assessment.authenticity.tier dev_platform_profiles.followers
        dev_platform_profiles.following dev_platform_profiles.metadata.created_at
        dev_platform_profiles.public_repo_count dev_platform_profiles.total_repos
        dev_platform_profiles.total_stars dev_platform_profiles.max_stars
        dev_platform_profiles.median_stars research_profiles.article_count
        research_profiles.co_author_count research_profiles.citations_count.all
        research_profiles.citations_count.recent research_profiles.h_index.all
        research_profiles.h_index.recent research_profiles.i10_index.all
        research_profiles.i10_index.recent
        research_profiles.metadata.last_scraped_source""".split()),
    "has_all_prefixes": ("experience.employment_details.", "education.schools.",
                         "certifications.", "honors.", "dev_platform_profiles.repos.",
                         "research_profiles.articles.", "research_profiles.co_authors."),
    "geo_fields": None,  # docs don't say which person fields take geo operators
    "limit_max": 1000,
    "open_to_cards": {"CAREER_INTEREST", "HIRING_MANAGER", "VOLUNTEERING"},
    "not_filterable": {"contact.has_personal_email", "contact.has_phone_number",
                       "social_handles.professional_network_identifier.profile_url",
                       "basic_profile.normalized_title.similarity",
                       "basic_profile.normalized_title.confident", "research_profiles.id",
                       "research_profiles.profile_url", "research_profiles.thumbnail"},
    # filter path -> the path the response uses, for the `fields` list
    "field_twins": {"experience.employment_details.current.company_name":
                    "experience.employment_details.current.name",
                    "experience.employment_details.past.company_name":
                    "experience.employment_details.past.name"},
}

# ---------------------------------------------------------------- job
_j = {"crustdata_job_id": "i"}
_j.update(_expand("job_details.", "title category workplace_type source employment_type url", "s"))
_j["job_details.reposted_job"] = "b"
_j.update({"company.basic_info.company_id": "i", "company.basic_info.crustdata_company_id": "i",
           "company.basic_info.name": "s", "company.basic_info.primary_domain": "s",
           "company.basic_info.professional_network_id": "s",
           "company.basic_info.industries": "S", "company.headcount.total": "i",
           "company.headcount.range": "s", "company.headcount.largest_country": "s",
           "company.followers.count": "i", "company.revenue.estimated.lower_bound_usd": "i",
           "company.revenue.estimated.upper_bound_usd": "i",
           "company.revenue.acquisition_status": "s",
           "company.revenue.public_markets.stock_symbols": "S",
           "company.revenue.public_markets.fiscal_year_end": "s",
           "company.funding.total_investment_usd": "n", "company.funding.valuation_usd": "n",
           "company.funding.last_fundraise_date": "d", "company.funding.last_round_type": "s",
           "company.funding.num_funding_rounds": "i", "company.funding.investors": "S",
           "company.competitors.websites": "S", "company.locations.country": "s",
           "company.locations.state": "s", "company.locations.street_address": "s",
           "location": "g", "location.raw": "s", "location.city": "s",
           "location.district": "s", "location.state": "s", "location.country": "s",
           "content.description": "s", "technographics.technologies.name": "S",
           "technographics.technologies.category": "S",
           "technographics.technologies.super_category": "S",
           "metadata.date_added": "d", "metadata.date_updated": "d"})

JOB = {
    "endpoint": "/job/search",
    "top_keys": {"filters", "sorts", "limit", "cursor", "fields", "aggregations"},
    "unknown_top_key_is_error": True,
    "groups": {"and", "or", "all_of"},
    "ops": ALL_OPS - {"contains", "not_contains"},
    "fields": _j,
    "sortable": {"crustdata_job_id", "metadata.date_added", "metadata.date_updated",
                 "company.headcount.total", "company.followers.count",
                 "company.revenue.estimated.lower_bound_usd",
                 "company.funding.last_fundraise_date", "company.funding.num_funding_rounds",
                 "relevance"},
    "has_all_prefixes": ("technographics.",),
    "geo_fields": {"location"},
    "limit_max": 1000,
    "not_filterable": {"company.locations.city", "job_details.number_of_openings",
                       "technographics.total_technologies", "technographics.top_technologies"},
    "filter_only_fields": {"technographics.technologies.name"},
    "groupable": {"company.basic_info.company_id", "company.basic_info.crustdata_company_id",
                  "company.basic_info.industries", "company.basic_info.primary_domain",
                  "company.funding.last_round_type", "company.headcount.range",
                  "company.locations.country", "job_details.category",
                  "job_details.employment_type", "job_details.source", "job_details.title",
                  "job_details.workplace_type", "location.country"},
}

APIS = {"company": COMPANY, "person": PERSON, "job": JOB}
ENDPOINT_TO_API = {v["endpoint"]: k for k, v in APIS.items()}

COUNTRY_FIELDS = re.compile(r"(^|\.)country$")
