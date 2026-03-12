app_name = "alphax_group_bi"
app_title = "AlphaX Group BI"
app_publisher = "AlphaX"
app_description = "Configurable GL-driven MIS and P&L reporting"
app_email = "support@example.com"
app_license = "MIT"

fixtures = []

doctype_js = {
    "AGB Template": "public/js/agb_template.js",
}

app_include_css = ["/assets/alphax_group_bi/css/group_bi.css"]

after_install = "alphax_group_bi.install.after_install"
