import json
import requests
import re
import os
import argparse

CACHE_FILE = "image_cache.json"
CUSTOM_CARDS_FILE = "custom_cards.json"
TOKENS_FILE = "tokens/tokens.json"
S3_BASE_URL = "https://fowsim.s3.amazonaws.com/media/cards/"
FALLBACK_BASE_URL = "https://www.forceofwind.online/card/"
PLACEHOLDER_IMAGE = "https://fowsim.s3.amazonaws.com/static/img/none.000fb66afe5c.png"
SKIP_PREFIXES = ()

#  A paradoxical card is a reprint carrying the same name as the original printing. TCG Arena
#  matches a decklist entry by name and silently takes the first (oldest) card it finds, so the
#  two have to be told apart by name here as well. The suffix must stay in step with
#  CONS.TCGA_PARADOXICAL_SUFFIX in the fowsim export (tcga_list).
PARADOXICAL_TYPE = "Paradoxical"
PARADOXICAL_SUFFIX = " [Paradoxical]"

def load_custom_cards(custom_file):
    """Load custom cards from file to prepend to output"""
    if os.path.exists(custom_file):
        try:
            with open(custom_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}
    return {}

def load_image_cache(cache_file):
    """Load image cache from file"""
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}
    return {}

def save_image_cache(cache, cache_file):
    """Save image cache to file"""
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)

def find_uncached_cards(input_file, cache_file=CACHE_FILE):
    """Find all card IDs from input file that are not in the cache"""
    cache = load_image_cache(cache_file)

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    uncached = []

    for game_data in data.values():
        if 'clusters' not in game_data:
            continue
        for cluster in game_data['clusters']:
            if 'sets' not in cluster:
                continue
            for card_set in cluster['sets']:
                if 'cards' not in card_set:
                    continue
                for card in card_set['cards']:
                    card_id = card.get('id', '')
                    if card_id and card_id not in cache:
                        uncached.append(card_id)

    return uncached

def load_missing_images(missing_file="missing_images.txt"):
    """Load set of card IDs known to have no image"""
    if os.path.exists(missing_file):
        try:
            with open(missing_file, 'r', encoding='utf-8') as f:
                return set(line.strip() for line in f if line.strip())
        except IOError:
            return set()
    return set()

def get_image_url(card_id, cache, missing):
    """
    Check if image exists at S3, if not scrape from forceofwind.online.
    Returns the valid image URL and updates cache.
    """
    # Skip cards with known missing prefixes
    if card_id.startswith(SKIP_PREFIXES):
        return ""

    # Skip cards already known to be missing
    if card_id in missing:
        return ""

    # Check cache first
    if card_id in cache:
        return cache[card_id]

    s3_url = f"{S3_BASE_URL}{card_id}.jpg"

    # Try HEAD request to S3 URL
    try:
        response = requests.head(s3_url, timeout=5)
        if response.status_code == 200:
            cache[card_id] = s3_url
            return s3_url
    except requests.RequestException:
        pass

    # Fallback: scrape from forceofwind.online
    # Replace * with %5E for the URL (site encoding)
    url_card_id = card_id.replace('*', '%5E') if card_id.endswith('*') else card_id
    fallback_url = f"{FALLBACK_BASE_URL}{url_card_id}/"
    try:
        response = requests.get(fallback_url, timeout=10)
        if response.status_code == 200:
            # Find first img with class="card-img"
            match = re.search(r'<img[^>]*class="card-img"[^>]*src="([^"]+)"', response.text)
            if match:
                image_url = match.group(1)
                if image_url == PLACEHOLDER_IMAGE:
                    return ""
                cache[card_id] = image_url
                return image_url
    except requests.RequestException:
        pass

    # Not found anywhere
    return ""

def parse_cost(cost_str):
    return 0

def is_paradoxical(types):
    """Check if card is a paradoxical reprint"""
    return PARADOXICAL_TYPE in types if types else False


def paradoxical_name(name, types):
    """The name TCG Arena should match on, kept unique against the original printing"""
    if is_paradoxical(types) and not name.endswith(PARADOXICAL_SUFFIX):
        return f"{name}{PARADOXICAL_SUFFIX}"
    return name


def get_card_type(types):
    if not types:
        return "Unknown"

    #  'Paradoxical' is a marker, not a card type, and it is listed first - dropping it keeps
    #  the fallback below from making a paradoxical Resonator or Regalia its own category
    types = [card_type for card_type in types if card_type != PARADOXICAL_TYPE]
    if not types:
        return "Unknown"

    if any("Sub-Ruler" in t for t in types):
        return "Sub_Ruler"
    
    if any("Magic Stone" in t for t in types):
        return "Magic_Stones"
    
    if any("Chant" in t for t in types):
        return "Chant"
    
    if any("Master Rune" in t for t in types):
        return "Master_Rune"

    if any("Addition" in t for t in types):
        return "Addition"
    
    if any("Extension Rule" in t for t in types):
        return "Extension_Rule"
    
    if "Rune" in types:
        return "Rune"

    return types[0]

def is_resonator(types):
    """Check if card is a Resonator"""
    return "Resonator" in types if types else False

def is_horizontal(types):
    """Check if card should be horizontal (Extension Rule cards)"""
    if not types:
        return False
    return "Extension Rule" in types or any("Extension" in t for t in types)

def convert_cards(input_file, output_file, check_images=True):
    """Convert cards.json to example.json format"""

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Load custom cards first (they go at the front of output)
    output = load_custom_cards(CUSTOM_CARDS_FILE)
    if output:
        print(f"Loaded {len(output)} custom cards from {CUSTOM_CARDS_FILE}")

    # Load token cards
    tokens = load_custom_cards(TOKENS_FILE)
    if tokens:
        output.update(tokens)
        print(f"Loaded {len(tokens)} tokens from {TOKENS_FILE}")

    missing_images = []  # Track cards without images

    # Load image cache and missing images list
    image_cache = load_image_cache(CACHE_FILE) if check_images else {}
    known_missing = load_missing_images() if check_images else set()
    card_count = 0
    total_cards = 0

    # Count total cards for progress
    for game_data in data.values():
        if 'clusters' in game_data:
            for cluster in game_data['clusters']:
                if 'sets' in cluster:
                    for card_set in cluster['sets']:
                        if 'cards' in card_set:
                            total_cards += len(card_set['cards'])

    # Process each game
    for game_key, game_data in data.items():
        if 'clusters' not in game_data:
            continue

        # Process each cluster
        for cluster in game_data['clusters']:
            if 'sets' not in cluster:
                continue

            # Process each set
            for card_set in cluster['sets']:
                set_code = card_set.get('code', '').lower()

                if 'cards' not in card_set:
                    continue

                # Process each card
                for card in card_set['cards']:
                    card_id = card.get('id', '')

                    # Skip if no ID
                    if not card_id:
                        continue

                    # Progress indicator
                    card_count += 1
                    if card_count % 100 == 0:
                        print(f"Processing card {card_count}/{total_cards}...")

                    # Get image URL (with caching)
                    if check_images:
                        image_url = get_image_url(card_id, image_cache, known_missing)
                        if not image_url or image_url == PLACEHOLDER_IMAGE:
                            missing_images.append(card_id)
                            continue  # Skip cards without images or with placeholder
                    else:
                        image_url = f"{S3_BASE_URL}{card_id}.jpg"

                    # Check if this is a J-card (backface) or *-card (split/double-faced)
                    is_j_card = card_id.endswith('J')
                    is_star_card = card_id.endswith('*')
                    base_id = card_id[:-1] if (is_j_card or is_star_card) else card_id

                    if is_j_card:
                        if base_id in output:
                            # Add as backface to existing card (J-Ruler back face)
                            card_types = card.get('type', [])
                            #  The marker is usually on the front side, but either half of a
                            #  paradoxical ruler can carry it, so the front's name is marked too
                            output[base_id]['name'] = paradoxical_name(output[base_id]['name'], card_types)
                            output[base_id]['face']['back'] = {
                                'name': card.get('name', ''),
                                'type': get_card_type(card_types),
                                'cost': parse_cost(card.get('cost', '')),
                                'isHorizontal': is_horizontal(card_types),
                                'image': image_url
                            }

                            # Add ATK/DEF if it's a Resonator
                            if is_resonator(card.get('type', [])):
                                atk = card.get('ATK', '')
                                def_val = card.get('DEF', '')
                                output[base_id]['face']['back']['ATK'] = atk if atk else ''
                                output[base_id]['face']['back']['DEF'] = def_val if def_val else ''
                                output[base_id]['ATK'] = atk if atk else ''
                                output[base_id]['DEF'] = def_val if def_val else ''
                        else:
                            # J-card without a base card - add as standalone with J-card as front
                            card_types = card.get('type', [])
                            card_type = get_card_type(card_types)
                            colours = card.get('colour', [])
                            horizontal = is_horizontal(card_types)

                            card_entry = {
                                'id': card_id,
                                'name': paradoxical_name(card.get('name', ''), card_types),
                                'type': card_type,
                                'face': {
                                    'front': {
                                        'name': card.get('name', ''),
                                        'type': card_type,
                                        'cost': parse_cost(card.get('cost', '')),
                                        'isHorizontal': horizontal,
                                        'image': image_url
                                    }
                                },
                                'Colors': colours,
                                'Card type': ' - '.join(card_types) if card_types else '',
                                'Color identity': colours,
                                'set': set_code,
                                'isHorizontal': horizontal,
                                'cost': parse_cost(card.get('cost', ''))
                            }

                            # Add ATK/DEF if it's a Resonator
                            if is_resonator(card_types):
                                atk = card.get('ATK', '')
                                def_val = card.get('DEF', '')
                                card_entry['ATK'] = atk if atk else ''
                                card_entry['DEF'] = def_val if def_val else ''
                                card_entry['face']['front']['ATK'] = atk if atk else ''
                                card_entry['face']['front']['DEF'] = def_val if def_val else ''

                            output[card_id] = card_entry
                    elif is_star_card:
                        # Update main entry with split card naming
                        if base_id in output:
                            card_types = card.get('type', [])
                            card_name_1 = output[base_id]['face']['front']['name']
                            card_name_2 = card.get('name', '')
                            card_type_1 = output[base_id]['Card type']
                            card_type_2 = ' - '.join(card_types) if card_types else ''

                            #  Either half carrying the marker makes the whole card a reprint,
                            #  and the suffix belongs after both names rather than in the middle
                            combined_types = card_types if is_paradoxical(card_types) else []
                            if PARADOXICAL_TYPE in card_type_1:
                                combined_types = [PARADOXICAL_TYPE]
                            output[base_id]['name'] = paradoxical_name(
                                f"{card_name_1} // {card_name_2}", combined_types
                            )
                            output[base_id]['Card type'] = f"{card_type_1} // {card_type_2}"

                            # Add back face if it's a Sub-Ruler
                            if any("Sub-Ruler" in t for t in card_types) or any("Resonator" in t for t in card_types) or any("Addition" in t for t in card_types) or any("Regalia" in t for t in card_types):
                                output[base_id]['face']['back'] = {
                                    'name': card.get('name', ''),
                                    'type': get_card_type(card_types),
                                    'cost': parse_cost(card.get('cost', '')),
                                    'isHorizontal': is_horizontal(card_types),
                                    'image': image_url
                                }
                    else:
                        # Create new card entry
                        card_types = card.get('type', [])
                        card_type = get_card_type(card_types)
                        colours = card.get('colour', [])
                        horizontal = is_horizontal(card_types)

                        card_entry = {
                            'id': card_id,
                            'name': paradoxical_name(card.get('name', ''), card_types),
                            'type': card_type,
                            'face': {
                                'front': {
                                    'name': card.get('name', ''),
                                    'type': card_type,
                                    'cost': parse_cost(card.get('cost', '')),
                                    'isHorizontal': horizontal,
                                    'image': image_url
                                }
                            },
                            'Colors': colours,
                            'Card type': ' - '.join(card_types) if card_types else '',
                            'Color identity': colours,
                            'set': set_code,
                            'isHorizontal': horizontal,
                            'cost': parse_cost(card.get('cost', ''))
                        }

                        # Add ATK/DEF if it's a Resonator
                        if is_resonator(card.get('type', [])):
                            atk = card.get('ATK', '')
                            def_val = card.get('DEF', '')
                            card_entry['ATK'] = atk if atk else ''
                            card_entry['DEF'] = def_val if def_val else ''
                            card_entry['face']['front']['ATK'] = atk if atk else ''
                            card_entry['face']['front']['DEF'] = def_val if def_val else ''

                        output[card_id] = card_entry

    # Save image cache
    if check_images:
        save_image_cache(image_cache, CACHE_FILE)
        print(f"Image cache saved to: {CACHE_FILE}")

        # Export missing images list
        if missing_images:
            missing_file = "missing_images.txt"
            with open(missing_file, 'w', encoding='utf-8') as f:
                for card_id in missing_images:
                    f.write(f"{card_id}\n")
            print(f"Cards without images ({len(missing_images)}): {missing_file}")

    # Write output
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Conversion complete! Processed {len(output)} cards.")
    if check_images and missing_images:
        print(f"Excluded {len(missing_images)} cards without images.")
    print(f"Output written to: {output_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Convert FoW cards.json to output format')
    parser.add_argument('--uncached', action='store_true',
                        help='Output card IDs that are not in the image cache')
    parser.add_argument('--no-images', action='store_true',
                        help='Skip image checking (faster)')
    parser.add_argument('--input', default='cards.json',
                        help='Input file (default: cards.json)')
    parser.add_argument('--output', default='cards_fow.json',
                        help='Output file (default: cards_fow.json)')

    args = parser.parse_args()

    if args.uncached:
        uncached = find_uncached_cards(args.input)
        print(f"Found {len(uncached)} uncached card IDs:")
        for card_id in uncached:
            print(card_id)
    else:
        convert_cards(args.input, args.output, check_images=not args.no_images)
