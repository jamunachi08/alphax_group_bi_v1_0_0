from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="alphax_group_bi",
    version="1.0.0",
    description="AlphaX Group BI for ERPNext / Frappe Cloud",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="OpenAI for AlphaX",
    author_email="support@example.com",
    packages=find_packages(),
    include_package_data=True,
    zip_safe=False,
    install_requires=[],
)
