package com.selvo.web;

import com.selvo.data.ProductRepository;
import com.selvo.util.ProductImage;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * Product pictures.
 * 1. If a photo exists in the photo folder (selvo.photo-dir, default ../product_photos) named
 *    P0001.jpg / .jpeg / .png / .webp, that photo is shown.
 * 2. Otherwise a simple drawing is made from the product's type, colour, pattern and fabric.
 * New photos dropped into the folder show up without restarting the app.
 */
@Controller
public class ImageController {
    private static final String[][] TYPES = {
            {".jpg", "image/jpeg"}, {".jpeg", "image/jpeg"}, {".png", "image/png"}, {".webp", "image/webp"}};

    private final ProductRepository products;
    private final Path photoDir;

    public ImageController(ProductRepository products,
                           @Value("${selvo.photo-dir:../product_photos}") String photoDir) {
        this.products = products;
        this.photoDir = Path.of(photoDir).toAbsolutePath().normalize();
    }

    /** Same picture under a .jpg address, so Cloudflare (ketro.in) caches it at its edge servers. */
    @GetMapping("/img/product/{id}.jpg")
    public ResponseEntity<?> productImageJpg(@PathVariable String id) throws IOException {
        return productImage(id);
    }

    @GetMapping("/img/product/{id}")
    public ResponseEntity<?> productImage(@PathVariable String id) throws IOException {
        if (!id.matches("[A-Za-z0-9_-]{1,20}")) return ResponseEntity.badRequest().build();
        for (String[] t : TYPES) {
            for (String name : new String[]{id + t[0], id.toUpperCase() + t[0], id.toLowerCase() + t[0]}) {
                Path f = photoDir.resolve(name);
                if (Files.isRegularFile(f)) {
                    return ResponseEntity.ok()
                            .contentType(MediaType.valueOf(t[1]))
                            .cacheControl(CacheControl.maxAge(1, TimeUnit.DAYS).cachePublic())
                            .body(Files.readAllBytes(f));
                }
            }
        }
        return drawing(id);
    }

    @GetMapping("/img/product/{id}.svg")
    public ResponseEntity<?> drawing(@PathVariable String id) {
        Map<String, Object> p = products.find(id);
        if (p == null) return ResponseEntity.status(HttpStatus.NOT_FOUND).build();
        String svg = ProductImage.svg(str(p.get("product_type")), str(p.get("colour")), str(p.get("pattern")),
                str(p.get("fabric")));
        return ResponseEntity.ok()
                .contentType(MediaType.valueOf("image/svg+xml"))
                .cacheControl(CacheControl.maxAge(1, TimeUnit.MINUTES))
                .body(svg);
    }

    private static String str(Object o) {
        return o == null ? null : o.toString();
    }
}
