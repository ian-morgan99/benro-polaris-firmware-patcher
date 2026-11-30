#include <string.h>
#include <stdlib.h>
static int
_confname_is_path (const char *confname)
{
	const char *slash;

	if (!confname || strncmp (confname, "/main/", 6))
		return 0;
	slash = strrchr (confname + 6, '/');
	/* Needs a non-empty section and a non-empty leaf. */
	return slash && (slash > confname + 6) && slash[1];
}
_confname_leaf (const char *confname)
{
	const char *slash;

	if (!_confname_is_path (confname))
		return confname;
	slash = strrchr (confname + 6, '/');
	return slash + 1;
}
static int
_confname_section_matches (const char *confname, const char *menu_name)
{
	const char *slash;
	size_t	len;

	if (!_confname_is_path (confname))
		return 1;
	slash = strrchr (confname + 6, '/');
	len = slash - (confname + 6);
	if (!menu_name || strlen (menu_name) != len)
		return 0;
	return !strncmp (menu_name, confname + 6, len);
}
static int
_confname_matches (const char *confname, const char *menu_name, const char *entry_name)
{
	return _confname_section_matches (confname, menu_name) &&
		!strcmp (_confname_leaf (confname), entry_name);
}
