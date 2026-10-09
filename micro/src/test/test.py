from util import urlDecode
def testUrlDecode():
    # 1. Standard ASCII + plus as space
    assert urlDecode("Hello+World%21") == "Hello World!"

    # 2. Permitted control character (newline)
    assert urlDecode("Line1%0ALine2", disallowAllNonPrintables=False) == "Line1\nLine2"

    # 3. Disallow control character
    try:
        urlDecode("Line1%0ALine2", disallowAllNonPrintables=True)
        assert False, "Should have rejected newline"
    except ValueError:
        pass

    # 4. Null byte injection attempt (%00)
    try:
        urlDecode("admin%00bypass")
        assert False, "Should have rejected null byte"
    except ValueError:
        pass

    # 5. Multi-byte UTF-8 character (German sharp S: ß -> %C3%9F)
    assert urlDecode("Stra%C3%9Fe", outEncoding="utf-8") == "Straße"

    # 6. Reject multi-byte UTF-8 when outEncoding="ascii"
    try:
        urlDecode("Stra%C3%9Fe", outEncoding="ascii")
        assert False, "Should have rejected non-ASCII byte"
    except ValueError:
        pass

    # 7. Malformed hex sequence (%GG)
    try:
        urlDecode("invalid%GGsequence")
        assert False, "Should have rejected invalid hex"
    except ValueError:
        pass

    print("All URL decode tests passed!")