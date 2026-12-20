# Third-party notices

FigFerry's implementation and included demonstration scene are maintained independently. [Scientific Illustrator](https://github.com/icebird1998/scientific-illustrator) inspired the workflow. This initial implementation does not vendor its source or assets.

The project code is available under [MIT](LICENSE). External packages retain their respective licenses. Consult the license files shipped with the exact installed versions for redistribution terms.

| Component | Use | License family |
|---|---|---|
| python-pptx | PowerPoint files | MIT |
| mcp, Pydantic | Tool protocol and validation | MIT |
| Pillow | Local raster handling | MIT-CMU |
| lxml | XML support | BSD-3-Clause |
| defusedxml | Hardened XML parsing | PSF |
| pypdfium2 | Optional PDF rendering | Apache-2.0 or BSD-3-Clause plus PDFium notices |
| resvg-py | Optional rendering with local fonts | MIT plus dependency notices |
| Hatchling, pytest, Ruff | Build and development | MIT |

LibreOffice including its optional system Python UNO binding, draw.io Desktop and Poppler run as external programs if installed. Microsoft YaHei is requested by name. These programs and font files are not included in the package.
