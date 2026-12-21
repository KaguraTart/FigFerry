# Third-party notices

## Scientific Illustrator

FigFerry incorporates adaptations from [Scientific Illustrator v1.5.4](https://github.com/icebird1998/scientific-illustrator/tree/v1.5.4/plugins/scientific-illustrator). The Python modules `routing`, `file_audit`, `layout` and `review` adapt parts of the PowerPoint `Invoke-AuditFigure` and draw.io `auditFigure` routines, including segment clipping, strict crossings and layout checks. The workflow and Skill adapt the reconstruction, audit and correction instructions. The original license follows.

```
MIT License

Copyright (c) 2026 一个地质博士 (icebird1998)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Other components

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
